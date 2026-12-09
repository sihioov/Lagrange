#!/usr/bin/env python3
"""Cargo rustc wrapper for the hosted D1 build's public polars-core unit."""

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import signal
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import tomllib


CACHE_DIR = Path("/tmp/paper-d1-cache")
BUILD_ROOT = Path("/build")
TARGET_DIR = Path("/cargo-target/release/deps")
REGISTRY_NAME = "index.crates.io"
SOURCE = "registry+https://github.com/rust-lang/crates.io-index"
VERSION = "0.54.4"
CHECKSUM = "3e5924fc46306054bae78f9d35ea5e404cf185baa7f170eb55a16ff95191069c"
EMIT = "--emit=dep-info,metadata,link"
MAGIC = b"D1RUST01"
HEADER = struct.Struct(">8s32s32s32s32sQQ")
MAX_CACHE = 512 * 1024 * 1024
MAX_METADATA = 96 * 1024 * 1024
MAX_DEP_INFO = 4 * 1024 * 1024
MAX_SOURCE = 16 * 1024 * 1024
CHUNK = 1024 * 1024
# The fixture namespace selects private BuildKit mounts and changes every run.
# Cargo's jobserver descriptors and the builder container name also vary.
VOLATILE_ENV = {"CARGO_MAKEFLAGS", "HOSTNAME", "RUST_ARTIFACT_CACHE_NAMESPACE", "_"}


@contextmanager
def open_regular(path, limit=None):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or (limit is not None and info.st_size > limit):
            raise ValueError("invalid file")
        yield handle, info.st_size


def file_digest(path, limit=None):
    with open_regular(path, limit) as (handle, _):
        return hashlib.file_digest(handle, "sha256").digest()


@contextmanager
def staged_file(directory):
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".paper-d1-", delete=False) as handle:
        path = Path(handle.name)
        try:
            yield handle, path
        finally:
            path.unlink(missing_ok=True)


def option_values(arguments, option):
    return [value for name, value in zip(arguments, arguments[1:]) if name == option]


@dataclass(frozen=True)
class Unit:
    source: Path
    archive: Path
    dep_info: Path
    metadata: Path
    rlib: Path
    externs: tuple[Path, ...]


def identify(arguments):
    if ([value for value in arguments if value.startswith("--emit")] != [EMIT]
            or option_values(arguments, "--crate-type") != ["lib"]
            or option_values(arguments, "--cap-lints") != ["allow"]
            or [value for value in arguments if value.startswith("--error-format")] != ["--error-format=json"]
            or not any(value.startswith("--json=") and "artifacts" in value[7:].split(",")
                       for value in arguments)
            or option_values(arguments, "--out-dir") != [str(TARGET_DIR)]
            or any(value.startswith(("@", "-o", "--extern=", "--out-dir=", "incremental=",
                                     "-Cincremental=", "--codegen=incremental=")) for value in arguments)):
        raise ValueError("unsupported rustc invocation")
    (suffix,) = [value.removeprefix("extra-filename=")
                 for value in option_values(arguments, "-C") if value.startswith("extra-filename=")]
    if not re.fullmatch(r"-[0-9a-f]{16}", suffix):
        raise ValueError("unexpected output suffix")

    cargo_home = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
    registry = cargo_home / "registry"
    source = Path(os.environ["CARGO_MANIFEST_DIR"])
    namespace, directory = source.relative_to(registry / "src").parts
    if (not re.fullmatch(re.escape(REGISTRY_NAME) + r"-[0-9a-f]{16}", namespace)
            or directory != f"polars-core-{VERSION}"
            or source.resolve() != source
            or arguments.count(str(source / "src/lib.rs")) != 1):
        raise ValueError("unexpected registry source")

    externs = []
    for value in option_values(arguments, "--extern"):
        name, path = value.split("=", 1)
        extern = Path(path)
        if (not re.fullmatch(r"[a-zA-Z0-9_]+", name) or extern.parent != TARGET_DIR
                or extern.suffix not in {".rmeta", ".rlib", ".so"}):
            raise ValueError("unexpected extern")
        externs.append(extern)
    return Unit(source, registry / "cache" / namespace / f"{directory}.crate",
                TARGET_DIR / f"polars_core{suffix}.d", TARGET_DIR / f"libpolars_core{suffix}.rmeta",
                TARGET_DIR / f"libpolars_core{suffix}.rlib", tuple(externs))


def verify_public_source(unit):
    with open_regular(BUILD_ROOT / "Cargo.lock", MAX_SOURCE) as (lock, _):
        lock_bytes = lock.read()
    packages = tomllib.loads(lock_bytes.decode())["package"]
    locked = [package for package in packages if package["name"] == "polars-core"]
    if len(locked) != 1 or any(locked[0].get(key) != value for key, value in
                              (("source", SOURCE), ("version", VERSION), ("checksum", CHECKSUM))):
        raise ValueError("unexpected Cargo.lock package")

    # Cargo's unpacked registry tree may survive multiple builds. Check its bytes
    # against the original checksum-locked archive before trusting it as public.
    files = set()
    with open_regular(unit.archive, MAX_SOURCE) as (archive, _):
        if hashlib.file_digest(archive, "sha256").hexdigest() != CHECKSUM:
            raise ValueError("unexpected crate checksum")
        archive.seek(0)
        with tarfile.open(fileobj=archive, mode="r:gz") as package:
            for member in package:
                parts = PurePosixPath(member.name).parts
                if (len(parts) < 2 or parts[0] != unit.source.name or ".." in parts
                        or not member.isfile() or member.size > MAX_SOURCE):
                    raise ValueError("unexpected crate archive entry")
                relative = Path(*parts[1:])
                if relative in files:
                    raise ValueError("duplicate crate archive entry")
                files.add(relative)
                with package.extractfile(member) as original:
                    if (hashlib.file_digest(original, "sha256").digest()
                            != file_digest(unit.source / relative, MAX_SOURCE)):
                        raise ValueError("unexpected unpacked source bytes")
    actual = set()
    for path in unit.source.rglob("*"):
        mode = path.lstat().st_mode
        if stat.S_ISDIR(mode):
            continue
        if not stat.S_ISREG(mode):
            raise ValueError("unexpected unpacked source file")
        actual.add(path.relative_to(unit.source))
    if actual - {Path(".cargo-ok")} != files:
        raise ValueError("unexpected unpacked source tree")
    return hashlib.sha256(lock_bytes).hexdigest()


def unit_key(cache_id, command, unit, lock_digest):
    environment = {name: value for name, value in os.environ.items() if name not in VOLATILE_ENV}
    material = [cache_id, command, os.getcwd(), lock_digest, environment,
                [file_digest(path).hex() for path in unit.externs]]
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).digest()


def copy_bytes(source, target, size, magic):
    prefix = source.read(len(magic))
    if prefix != magic or size < len(magic):
        raise ValueError("unexpected compiler artifact format")
    target.write(prefix)
    digest = hashlib.sha256()
    digest.update(prefix)
    size -= len(prefix)
    while size:
        block = source.read(min(CHUNK, size))
        if not block:
            raise ValueError("truncated cache entry")
        target.write(block)
        digest.update(block)
        size -= len(block)
    return digest.digest()


def save_payload(unit, key):
    with (open_regular(unit.metadata, MAX_METADATA) as (metadata, meta_size),
          open_regular(unit.rlib, MAX_CACHE) as (rlib, rlib_size),
          staged_file(CACHE_DIR) as (output, stage)):
        if not meta_size or not rlib_size or HEADER.size + meta_size + rlib_size > MAX_CACHE:
            raise ValueError("cache artifacts exceed bounds")
        output.seek(HEADER.size)
        meta_hash = copy_bytes(metadata, output, meta_size, b"rust\0\0\0")
        rlib_hash = copy_bytes(rlib, output, rlib_size, b"!<arch>\n")
        dep_hash = file_digest(unit.dep_info, MAX_DEP_INFO)
        output.seek(0)
        output.write(HEADER.pack(MAGIC, key, dep_hash, meta_hash, rlib_hash, meta_size, rlib_size))
        output.close()
        stage.replace(CACHE_DIR / "cache.bin")


def stage_payload(payload, size, unit, key, stack):
    header = payload.read(HEADER.size)
    if len(header) != HEADER.size:
        raise ValueError("truncated cache header")
    magic, cached_key, dep_hash, meta_hash, rlib_hash, meta_size, rlib_size = HEADER.unpack(header)
    if (magic != MAGIC or not 0 < meta_size <= MAX_METADATA or not rlib_size
            or HEADER.size + meta_size + rlib_size != size):
        raise ValueError("invalid cache header")
    if cached_key != key:
        return None
    staged = []
    for path, length, digest, prefix in (
        (unit.metadata, meta_size, meta_hash, b"rust\0\0\0"),
        (unit.rlib, rlib_size, rlib_hash, b"!<arch>\n"),
    ):
        output, tmp = stack.enter_context(staged_file(path.parent))
        if copy_bytes(payload, output, length, prefix) != digest:
            raise ValueError("invalid cache digest")
        output.close()
        staged.append((tmp, path))
    return dep_hash, staged


def complete_dep_info(unit, expected_hash):
    with open_regular(unit.dep_info, MAX_DEP_INFO) as (handle, _):
        dep_only = handle.read()
    rule, separator, remainder = dep_only.partition(b"\n\n")
    prefix = os.fsencode(unit.dep_info) + b": "
    if not separator or not rule.startswith(prefix) or b"\n" in rule:
        raise ValueError("unexpected dep-info-only output")
    # rustc's dep-info-only output omits the targets for the absent emissions.
    # Require the reconstructed output to match the original full build bytes.
    prereqs = rule.removeprefix(prefix)
    full = b"\n\n".join([rule, os.fsencode(unit.rlib) + b": " + prereqs,
                         os.fsencode(unit.metadata) + b": " + prereqs, remainder])
    if hashlib.sha256(full).digest() != expected_hash:
        raise ValueError("dependency info changed")
    unit.dep_info.write_bytes(full)


def reuse_payload(unit, key, command):
    with ExitStack() as stack:
        try:
            payload, size = stack.enter_context(open_regular(CACHE_DIR / "cache.bin", MAX_CACHE))
        except FileNotFoundError:
            return "miss"
        entry = stage_payload(payload, size, unit, key, stack)
        if entry is None:
            return "miss"
        dep_hash, staged = entry
        dep_command = ["--emit=dep-info" if value == EMIT else value for value in command]
        result = subprocess.run(dep_command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                close_fds=False, check=False)
        if result.returncode:
            return "invalid"
        complete_dep_info(unit, dep_hash)
        for tmp, path in staged:
            tmp.replace(path)

    sys.stdout.buffer.write(result.stdout)
    sys.stdout.buffer.flush()
    sys.stderr.buffer.write(result.stderr)
    for path, emit in ((unit.metadata, "metadata"), (unit.rlib, "link")):
        message = {"$message_type": "artifact", "artifact": str(path), "emit": emit}
        sys.stderr.buffer.write(json.dumps(message, separators=(",", ":"), ensure_ascii=False).encode() + b"\n")
    sys.stderr.buffer.flush()
    return "hit"


def record(status):
    try:
        with staged_file(CACHE_DIR) as (handle, stage):
            handle.write(f"{status}\n".encode())
            handle.close()
            stage.replace(CACHE_DIR / "result")
    except OSError:
        pass


def main(command):
    compiler, *arguments = command
    cache_id = os.environ.get("PAPER_D1_CACHE_ID", "")
    if (not re.fullmatch(r"[a-f0-9]{64}", cache_id)
            or option_values(arguments, "--crate-name") != ["polars_core"]
            or os.environ.get("CARGO_PKG_NAME") != "polars-core"
            or os.environ.get("CARGO_PKG_VERSION") != VERSION):
        os.execvp(compiler, command)

    try:
        unit = identify(arguments)
        lock_digest = verify_public_source(unit)
        key = unit_key(cache_id, command, unit, lock_digest)
    except (KeyError, OSError, ValueError, tarfile.TarError) as error:
        known = str(error) if type(error) is ValueError and re.fullmatch(r"[a-zA-Z -]{1,70}", str(error)) else type(error).__name__
        with open("/tmp/paper-d1-probe-reasons", "a") as probe:
            print("declined", known, file=probe)
        record("unavailable")
        os.execvp(compiler, command)

    try:
        status = reuse_payload(unit, key, command)
    except (OSError, ValueError) as error:
        known = str(error) if type(error) is ValueError and re.fullmatch(r"[a-zA-Z -]{1,70}", str(error)) else type(error).__name__
        with open("/tmp/paper-d1-probe-reasons", "a") as probe:
            print("declined", known, file=probe)
        status = "invalid"
    if status == "hit":
        record(status)
        return 0

    result = subprocess.run(command, close_fds=False, check=False)
    if result.returncode:
        record("unavailable")
        if result.returncode < 0:
            sig = -result.returncode
            if sig not in {signal.SIGKILL, signal.SIGSTOP}:
                signal.signal(sig, signal.SIG_DFL)
            os.kill(os.getpid(), sig)
        return result.returncode

    try:
        save_payload(unit, key)
    except (OSError, ValueError) as error:
        known = str(error) if type(error) is ValueError and re.fullmatch(r"[a-zA-Z -]{1,70}", str(error)) else type(error).__name__
        with open("/tmp/paper-d1-probe-reasons", "a") as probe:
            print("declined", known, file=probe)
        status = "unavailable"
    record(status)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

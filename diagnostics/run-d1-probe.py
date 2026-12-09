#!/usr/bin/env python3
"""Build one real D1 ELF using the candidate's official production producer."""

from contextlib import redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time
import types


RECIPE, BIN = "D1", "api-server"
MILLISECOND = 1_000_000
MINUTE = 60_000 * MILLISECOND
HASH = re.compile(r"[a-f0-9]{64}")
LIMIT = 512 * 1024 * 1024
WITNESSES = {
    "DOCKER_HUB_RATE_LIMIT": b"toomanyrequests",
    "DOCKER_NETWORK": b"failed to resolve source metadata",
    "ALPINE_PACKAGES": b"unable to select packages",
    "CARGO_REGISTRY": b"failed to get",
    "DISK_FULL": b"no space left",
}
COMPARABLE = (
    "candidate", "input_sha256", "k_sha256", "h_sha256", "lock_sha256",
    "native_identity_sha256", "elf_sha256", "elf_bytes",
)


def load_driver(source):
    script = source / "scripts/ops/build-paper-fixture-images.sh"
    code = script.read_text().split("<<'PY'\n", 1)[1].rsplit("\nPY\n", 1)[0]
    driver = types.ModuleType("d1_probe_driver")
    driver.__file__ = str(script)
    sys.modules[driver.__name__] = driver
    exec(compile(code, str(script), "exec"), driver.__dict__)
    return driver


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def secure_download(cache_dir, expected):
    if not HASH.fullmatch(expected):
        raise ValueError("invalid seed digest")
    directory = os.open(cache_dir, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        identity = os.fstat(directory)
        if (identity.st_uid != os.geteuid() or stat.S_IMODE(identity.st_mode) != 0o700
                or os.listdir(directory) != ["cache.bin"]):
            raise ValueError("invalid seed directory")
        fd = os.open("cache.bin", os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
        try:
            identity = os.fstat(fd)
            if (not stat.S_ISREG(identity.st_mode) or identity.st_uid != os.geteuid()
                    or identity.st_nlink != 1 or not 0 < identity.st_size <= LIMIT):
                raise ValueError("invalid seed file")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError("seed digest mismatch")
            os.fchmod(fd, 0o600)
        finally:
            os.close(fd)
    finally:
        os.close(directory)


def read_receipt(driver, source, state, context, producer, commit):
    def regular(path, root=state, limit=65_536):
        return driver.read_regular_bytes(path, "d1-evidence", root, limit=limit)[0]

    request = driver.observation_json(regular(context / ".release-build/request.json"))
    artifact_raw = regular(producer / "artifact.json")
    artifact = driver.observation_json(artifact_raw)
    summary = driver.observation_json(regular(producer / "cargo-summary.json"))
    timing = driver.observation_json(regular(producer / "timing.json"))
    cargo_ms = timing["cargo_ms"]
    elf, magic = driver.hash_regular_file(producer / "bin" / BIN, "d1-elf", state)
    lock = hashlib.sha256(regular(source / "Cargo.lock", source, limit=1_048_576)).hexdigest()
    digest_keys = ("input_sha256", "k_sha256", "h_sha256")
    if (
        request["recipe"] != RECIPE or request["bins"] != [BIN]
        or request["source_commit"] != commit or request["cache_key"] != request["k_sha256"]
        or any(not HASH.fullmatch(request[name]) for name in digest_keys)
        or hashlib.sha256(regular(context / "Cargo.lock", limit=1_048_576)).hexdigest() != lock
        or artifact["bin"] != BIN or artifact["cargo_success"] is not True
        or any(artifact[name] != request[name] for name in
               ("source_commit", "package", "cache_key", "input_sha256", "h_sha256"))
        or artifact["compile_env"]["LAGRANGE_CODE_COMMIT"] != commit
        or regular(producer / "COMPLETE") != (hashlib.sha256(artifact_raw).hexdigest() + "\n").encode("ascii")
        or summary["format"] != "lagrange-cargo-summary-v1" or summary["cargo_success"] is not True
        or summary["observed_bin"] != BIN or summary["package"] != request["package"]
        or set(timing) != {"format", "cargo_ms"} or timing["format"] != "lagrange-cargo-timing-v1"
        or type(cargo_ms) is not int or not 0 < cargo_ms <= 65 * 60_000
        or summary["cargo_ms"] != cargo_ms
        or magic != b"\x7fELF" or elf["mode"] != "0755" or elf["bytes"] <= 0
        or elf["sha256"] != artifact["binary_sha256"]
    ):
        raise ValueError("D1 receipt bindings differ")
    return {
        "candidate": commit,
        "lock_sha256": lock,
        "native_identity_sha256": hashlib.sha256(regular(state / "native-identity.json")).hexdigest(),
        "elf_sha256": elf["sha256"],
        "elf_bytes": elf["bytes"],
        "cargo_ms": cargo_ms,
        **{name: request[name] for name in digest_keys},
    }


def sample(driver, source, commit, state, mode, expected_seed):
    started = time.monotonic_ns()
    deadline = started + 65 * MINUTE
    cleanup_deadline = deadline - 15_000 * MILLISECOND
    manifest = state / "release-manifest"
    driver.validate_path_arguments(str(source), commit, str(state), str(manifest), deadline)
    driver.assert_clean_source(source, commit)
    env_file, nonce = driver.create_private_state(source, state, manifest, commit)
    monitor = driver.ResourceMonitor(source, deadline)
    builder = "paper-d1-probe-" + nonce
    namespace = "fixture-" + nonce[:24]
    env = driver.process_environment(state, commit, builder, env_file)
    env["PAPER_D1_CACHE_EXPERIMENT"] = "1"
    if not driver.prepare_paper_d1_cache(source, state, nonce):
        raise ValueError("D1 named context preparation failed")
    seed = state / "tmp/paper-d1-cache/input/cache.bin"
    if mode == "cold":
        if os.path.lexists(seed) or expected_seed:
            raise ValueError("cold build was seeded")
    elif mode == "warm":
        info = seed.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) != 0o600 or not 0 < info.st_size <= LIMIT
                or not HASH.fullmatch(expected_seed) or file_digest(seed) != expected_seed):
            raise ValueError("warm build seed differs from cold")
    else:
        raise ValueError("unknown sample")

    # Both fresh builders use the same fallback mirror for the pinned Docker Hub digest.
    builder_config = state / "buildkit.toml"
    builder_config.write_text('[registry."docker.io"]\n  mirrors = ["mirror.gcr.io"]\n')
    cleanup = driver.CleanupStack()

    def run(argv, label, output=False):
        return driver.run_owned(argv, label, env, state, monitor.build_deadline_ns, output)

    def daemon(label):
        value = run(["docker", "info", "--format", "{{.ID}}"], label, output=True)
        if not value or "\n" in value or "\r" in value:
            raise ValueError("Docker daemon identity unavailable")
        return hashlib.sha256(value.encode()).hexdigest()

    try:
        monitor.check("before-d1-preflight")
        daemon_sha = daemon("daemon-identity-before")
        run(["docker", "compose", "--env-file", str(env_file), "--file",
             str(source / "deploy/compose/compose.yml"), "config", "--quiet"], "compose-config")
        builders = run(["docker", "buildx", "ls", "--format", "{{.Name}}"], "buildx-ls-before-create", output=True)
        if builder in {line.strip().removesuffix("*") for line in builders.splitlines()}:
            raise ValueError("private builder name collision")
        cleanup.push("buildx-builder", lambda: driver.cleanup_builder(builder, env, state, cleanup_deadline))
        run(["docker", "buildx", "create", "--name", builder, "--driver", "docker-container",
             "--buildkitd-config", str(builder_config)], "buildx-create")
        rows = run(["docker", "buildx", "ls", "--format", "{{.Name}}\t{{.DriverEndpoint}}"],
                   "buildx-driver", output=True)
        if [kind for name, _, kind in (line.partition("\t") for line in rows.splitlines())
                if name == builder] != ["docker-container"]:
            raise ValueError("private builder driver differs")
        run(["docker", "buildx", "inspect", "--bootstrap", builder], "buildx-bootstrap")
        monitor.check("after-d1-buildkit-bootstrap")
        helper = driver.HelperServer(source, commit, state, env_file, namespace, builder, env,
                                     monitor.build_deadline_ns, cleanup_deadline)
        cleanup.push("helper-server", helper.close)
        backend = driver.RealBackend(helper, monitor)
        pending = backend.make_context(RECIPE, state)
        backend.produce_native(pending, state)
        context = backend.make_context(RECIPE, state)
        monitor.check("before-d1-producer", helper.proc.pid)
        print("PAPER_D1_PRODUCER=START", file=sys.stderr, flush=True)
        producer_started = time.monotonic_ns()
        with redirect_stdout(sys.stderr):
            producer = backend.produce_bin(RECIPE, BIN, context, state)
        producer_ms = (time.monotonic_ns() - producer_started) // MILLISECOND
        if producer != str(state / "producers" / RECIPE / BIN):
            raise ValueError("official D1 producer returned unexpected output")
        record = read_receipt(driver, source, state, Path(context), Path(producer), commit)
        if daemon("daemon-identity-after") != daemon_sha:
            raise ValueError("Docker daemon identity changed")
    finally:
        cleanup.close()
    monitor.check("after-d1-cleanup", in_cleanup=True)

    driver.publish_paper_d1_cache(state)
    result = subprocess.run(
        ["/usr/bin/python3", "-I", "-B", str(source / "scripts/ci/paper_d1_cache.py"),
         "result", "--nonce", nonce],
        check=True, capture_output=True, text=True, timeout=15,
    ).stdout
    if result.encode() not in driver.PAPER_D1_CACHE_RESULTS:
        raise ValueError("unexpected D1 cache result")
    print("PAPER_D1_CACHE_RESULT=" + result.rstrip("\n"), file=sys.stderr, flush=True)
    return {**record, "sample": mode, "result": result.rstrip("\n"), "producer_ms": producer_ms,
            "runner_ms": (time.monotonic_ns() - started) // MILLISECOND,
            "daemon_sha256": daemon_sha, "imported_seed_sha256": expected_seed or None}


def emit_failure(driver, state, error):
    witnesses = set()
    for filename in ("native-identity.log", "producer-D1-api-server.log", "buildx-bootstrap.log"):
        path = state / "logs" / filename
        if path.is_file():
            with path.open("rb") as handle:
                tail = os.pread(handle.fileno(), 65536, max(0, path.stat().st_size - 65536))
            witnesses.update(name for name, snippet in WITNESSES.items() if snippet in tail)
    diagnostic = {**driver.failure_diagnostic(error), "witnesses": sorted(witnesses)}
    print("PAPER_D1_PROBE_FAILURE=" + json.dumps(diagnostic, sort_keys=True), file=sys.stderr, flush=True)


def render(evidence_path, output_path, summary_path):
    evidence = json.loads(evidence_path.read_bytes())
    model = "unavailable"
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "model name":
            value = value.strip()
            if re.fullmatch(r"[a-zA-Z0-9(). @+-]{1,128}", value):
                model = value
            break
    image_version = os.getenv("ImageVersion", "")
    if not re.fullmatch(r"[0-9.]{1,48}", image_version):
        image_version = "unavailable"
    evidence.update(runner_vcpus=len(os.sched_getaffinity(0)), runner_cpu_model=model,
                    runner_image_version=image_version)
    rendered = json.dumps(evidence, sort_keys=True, separators=(",", ":"))
    evidence_path.write_text(rendered + "\n")
    with output_path.open("a") as stream:
        stream.write(f"evidence={rendered}\n")
    with summary_path.open("a") as stream:
        stream.write(f"### D1 {evidence['sample']}\n\n```json\n")
        stream.write(json.dumps(evidence, sort_keys=True, indent=2) + "\n```\n")
    print("PAPER_D1_SAMPLE=" + rendered, flush=True)


def gate(evidence_path, mode, cold_json, expected_seed):
    evidence = json.loads(evidence_path.read_bytes())
    if mode == "cold":
        if evidence["sample"] != "cold" or evidence["result"] != "miss" or evidence["imported_seed_sha256"] is not None:
            raise ValueError("cold did not compile without a seed")
        return
    cold = json.loads(cold_json)
    compared = all(evidence[name] == cold[name] for name in COMPARABLE)
    different_daemons = evidence["daemon_sha256"] != cold["daemon_sha256"]
    print(f"PAPER_D1_SAME_ELF_AND_INPUTS={str(compared).lower()}")
    print(f"PAPER_D1_FRESH_DAEMON={str(different_daemons).lower()}")
    if (mode != "warm" or evidence["sample"] != "warm" or evidence["result"] != "hit"
            or cold["sample"] != "cold" or cold["result"] != "miss"
            or not HASH.fullmatch(expected_seed) or evidence["imported_seed_sha256"] != expected_seed
            or not compared or not different_daemons):
        raise ValueError("warm D1 evidence failed comparison")


def main(argv):
    operation, *args = argv
    if operation == "secure-download":
        directory, expected = args
        secure_download(Path(directory), expected)
    elif operation == "sample":
        source, commit, state, mode, expected = args
        driver = load_driver(Path(source))
        try:
            evidence = sample(driver, Path(source), commit, Path(state), mode, expected)
        except Exception as error:
            emit_failure(driver, Path(state), error)
            return 1
        print(json.dumps(evidence, sort_keys=True, separators=(",", ":")))
    elif operation == "render":
        render(*(Path(path) for path in args))
    elif operation == "gate":
        evidence, mode, cold_json, expected = args
        gate(Path(evidence), mode, cold_json, expected)
    else:
        raise ValueError("unknown probe operation")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit("PAPER_D1_PROBE=FAILED_CLOSED") from None

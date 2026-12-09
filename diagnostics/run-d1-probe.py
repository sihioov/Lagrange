#!/usr/bin/env python3
"""Run the original D1 producer up to the selected rustc invocation."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import types


ORIGINAL_K = "b0617ef2b3c362bc5eb4eb043f7cf7b990577356b0d2217c00bc5cac98f122e6"
ORIGINAL_INPUT = "978036daa82c234c67c871d08365da06685d4ecf35ab0ea161136fae5f4d612b"
ORIGINAL_UNIT_KEY = "eb019b4e1fee25c9f4afe6db462c97c0977fcb1072dab3854cd1696e1589ec76"
FINGERPRINT_PATH = "/artifact-out/d1-fingerprint.json"
COMPILE = """    PAPER_D1_CACHE_EXPERIMENT=1 RELEASE_BUILD_LAYOUT_EXECUTION=1 \\
    /bin/sh -e /build/.release-build/release-build-layout.sh \\
      --builder /build/.release-build/request.json /artifact-out
"""
ARTIFACTS = "FROM scratch AS artifacts\nCOPY --from=builder /artifact-out/ /\n"
COMPILE_PROBE = (
    "    if " + COMPILE.lstrip().removesuffix("\n") + "; then exit 1; \\\n"
    "    else test \"$?\" = 1 \\\n"
    f"      && test -s {FINGERPRINT_PATH} \\\n"
    "      && grep -qF '(exit status: 86)' "
    "/artifact-out/.release-build/producer/api-server/cargo.stderr; fi\n"
)
WITNESSES = {
    "DOCKER_HUB_RATE_LIMIT": b"toomanyrequests",
    "DOCKER_NETWORK": b"failed to resolve source metadata",
    "ALPINE_PACKAGES": b"unable to select packages",
    "CARGO_REGISTRY": b"failed to get",
    "DISK_FULL": b"no space left",
}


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


def patch_dockerfile(path):
    generated = path.read_text()
    if generated.count(COMPILE) != 1 or not generated.endswith(ARTIFACTS):
        raise ValueError("D1 probe producer Dockerfile has an unexpected shape")
    path.write_text(generated.removesuffix(ARTIFACTS).replace(COMPILE, COMPILE_PROBE)
                    + f"FROM scratch AS artifacts\nCOPY --from=builder {FINGERPRINT_PATH} /d1-fingerprint.json\n")


def fingerprint_record(path, request, native, seed_sha256):
    with path.open("rb") as stream:
        data = stream.read(65_537)
    if not 0 < len(data) <= 65_536:
        raise ValueError("D1 fingerprint size outside bounds")
    result = json.loads(data)
    key = result["key"]
    seed = result["seed"]
    if (result["format"] != "paper-d1-fingerprint-v1"
            or not re.fullmatch(r"[a-f0-9]{64}", key)
            or seed["state"] != "present"
            or seed["payload_sha256"] != seed_sha256
            or seed["key"] != ORIGINAL_UNIT_KEY
            or seed["key_matches"] is not (seed["key"] == key)):
        raise ValueError("D1 fingerprint or seed evidence mismatch")
    return {
        "candidate": request["source_commit"],
        "k_sha256": request["k_sha256"],
        "official_k_matches": request["k_sha256"] == ORIGINAL_K,
        "input_sha256": request["input_sha256"],
        "h_sha256": request["h_sha256"],
        "native_identity_sha256": file_digest(native),
        "fingerprint": result,
    }


def emit_failure(driver, state, error):
    witnesses = set()
    for filename in ("native-identity.log", "producer-D1-api-server.log", "buildx-bootstrap.log"):
        path = state / "logs" / filename
        if path.is_file():
            with path.open("rb") as handle:
                for line in handle:
                    witnesses.update(name for name, snippet in WITNESSES.items() if snippet in line)
    print("PAPER_D1_PROBE_FAILURE=" + json.dumps({
        **driver.failure_diagnostic(error),
        "witnesses": sorted(witnesses),
    }, sort_keys=True, separators=(",", ":")), file=sys.stderr, flush=True)


def probe(source, commit, state, seed_sha256):
    driver = load_driver(source)
    deadline = time.monotonic_ns() + 25 * 60 * 1_000_000_000
    cleanup_deadline = deadline + 60 * 1_000_000_000
    manifest = state / "release-manifest"
    driver.validate_path_arguments(str(source), commit, str(state), str(manifest), deadline)
    driver.assert_clean_source(source, commit)
    env_file, nonce = driver.create_private_state(source, state, manifest, commit)
    builder = "paper-d1-probe-" + nonce
    namespace = "fixture-" + nonce[:24]
    env = driver.process_environment(state, commit, builder, env_file)
    env["PAPER_D1_CACHE_EXPERIMENT"] = "1"
    staging = state / "tmp/paper-d1-cache"
    builder_config = state / "buildkit.toml"
    try:
        if not driver.prepare_paper_d1_cache(source, state, nonce):
            raise ValueError("D1 named context preparation failed")
        if file_digest(staging / "input/cache.bin") != seed_sha256:
            raise ValueError("D1 staged seed digest mismatch")
        patch_dockerfile(staging / "Dockerfile")
        subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).with_name("fingerprint.py")),
             str(staging / "input/rustc-wrapper"), "--stop-at-fingerprint", "--output", FINGERPRINT_PATH],
            check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        # A previous probe needed the mirror due to Docker Hub rate limiting.
        builder_config.write_text('[registry."docker.io"]\n  mirrors = ["mirror.gcr.io"]\n')
        try:
            driver.run_owned(
                ["docker", "buildx", "create", "--name", builder, "--driver", "docker-container",
                 "--buildkitd-config", str(builder_config)],
                "buildx-create", env, state, deadline,
            )
            driver.run_owned(["docker", "buildx", "inspect", "--bootstrap", builder],
                             "buildx-bootstrap", env, state, deadline)
            helper = driver.HelperServer(source, commit, state, env_file, namespace, builder, env,
                                         deadline, cleanup_deadline)
            try:
                pending = helper.request("MAKE_CONTEXT", ("D1",))
                helper.request("PRODUCE_NATIVE", (pending,))
                context = helper.request("MAKE_CONTEXT", ("D1",))
                request = json.loads((Path(context) / ".release-build/request.json").read_bytes())
                if request["input_sha256"] != ORIGINAL_INPUT:
                    raise ValueError("D1 source input differs from the original hosted runs")
                print("PAPER_D1_PROBE=STARTING_D1", file=sys.stderr, flush=True)
                try:
                    helper.request("PRODUCE_BIN", ("D1", "api-server", context))
                except driver.BuildFailure as error:
                    # BuildKit exported the diagnostic alone. The original helper treats the
                    # missing producer directory as failure after the successful export.
                    if getattr(error, "producer_phase", None) != "OUTPUT_PRODUCER":
                        raise
                else:
                    raise ValueError("D1 unexpectedly produced a binary")
                return fingerprint_record(staging / "export/d1-fingerprint.json", request,
                                          state / "native-identity.json", seed_sha256)
            finally:
                helper.close()
        finally:
            driver.cleanup_builder(builder, env, state, cleanup_deadline)
    except Exception as error:
        emit_failure(driver, state, error)
        return None


if __name__ == "__main__":
    source, commit, state, seed_sha256 = sys.argv[1:]
    result = probe(Path(source), commit, Path(state), seed_sha256)
    if result is None:
        sys.exit(1)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))

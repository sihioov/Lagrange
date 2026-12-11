#!/usr/bin/env python3
"""Exercise D1 cache custody and producer argv without Docker."""

import contextlib
import io
import os
import pathlib
import stat
import subprocess
import tempfile
import unittest

if __package__:
    from .test_paper_fixture_images import DRIVER, ROOT
else:
    from test_paper_fixture_images import DRIVER, ROOT


DOCKERFILE = ROOT / "deploy/build/Dockerfile.rust-artifacts"
LAYOUT = ROOT / "scripts/ops/lib/release-build-layout.sh"
NONCE = "a" * 32


class PaperD1CacheBuilderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = pathlib.Path(self.temp.name)
        self.source = self.directory / "source clone"
        wrapper = self.source / "scripts/ops/paper_d1_rustc_cache.py"
        wrapper.parent.mkdir(parents=True)
        wrapper.write_text("#!/usr/bin/env python3\n")
        dockerfile = self.source / "deploy/build/Dockerfile.rust-artifacts"
        dockerfile.parent.mkdir(parents=True)
        dockerfile.write_bytes(DOCKERFILE.read_bytes())
        self.state = self.directory / ("lagrange-paper-fixture-build-" + NONCE)
        (self.state / "tmp").mkdir(parents=True)
        self.sibling = self.state.parent / ("lagrange-paper-d1-cache-" + NONCE)
        self.sibling.mkdir(mode=0o700)
        self.staging = self.state / "tmp/paper-d1-cache"
        self.output = self.state / "paper-d1-cache"

    def prepare(self):
        self.assertTrue(DRIVER.prepare_paper_d1_cache(self.source, self.state, NONCE))
        return self.staging / "input"

    def producer(self, recipe, bin_name, enabled, status=0):
        argv = self.state / "argv"
        environment = dict(os.environ, RELEASE_BUILD_LAYOUT_SOURCE_ROOT=str(self.source),
                           RELEASE_BUILD_LAYOUT_STATE_ROOT=str(self.state),
                           PAPER_STATE_ROOT=str(self.state), TEST_ARGV=str(argv),
                           RELEASE_BUILD_LAYOUT_COMMIT="1" * 40,
                           RELEASE_BUILD_LAYOUT_HELPER_SHA256="2" * 64,
                           RELEASE_BUILD_LAYOUT_CONFIG_SHA256="3" * 64,
                           RELEASE_BUILD_LAYOUT_CACHE_NAMESPACE="fixture-cache",
                           TEST_STATUS=str(status), TEST_BIN=bin_name)
        script = r'''
source "$1"
rbl_validate_native_identity() { return 0; }
rbl_k_hash() { printf '%s\n' compatibility-key; }
rbl_request_value() { printf '%s\n' compatibility-key; }
rbl_recipe_json() { printf '{"package":"%s","compile_commit":"present"}\n' "$TEST_BIN"; }
rbl_verify_producer() { [ -d "$1" ] && [ -f "$1/original" ]; }
rbl_capture_attempt_log() { shift 3; "$@"; }
docker() {
  printf '%s\0' "$@" >"$TEST_ARGV"
  [ "$TEST_STATUS" = 0 ] || return "$TEST_STATUS"
  while [ "$#" -ne 0 ]; do
    if [ "$1" = --output ]; then
      local output=${2#type=local,dest=}
      local official=$output/.release-build
      mkdir -p "$official/producer/$TEST_BIN"
      touch "$official/producer/$TEST_BIN/original"
      cp "$RELEASE_BUILD_LAYOUT_STATE_ROOT/native-identity.json" "$official/native-identity.json"
      if [ "$output" = "$RELEASE_BUILD_LAYOUT_STATE_ROOT/tmp/paper-d1-cache/export" ]; then
        mkdir "$output/paper-d1-cache-private"
        printf 'miss\n' >"$output/paper-d1-cache-private/result"
        printf 'cache\n' >"$output/paper-d1-cache-private/cache.bin"
      fi
      return
    fi
    shift
  done
  return 1
}
touch "$RELEASE_BUILD_LAYOUT_STATE_ROOT/native-identity.json"
rbl_produce_bin "$2" "$3" "$RELEASE_BUILD_LAYOUT_STATE_ROOT/context" \
  "$RELEASE_BUILD_LAYOUT_STATE_ROOT" "$4"
'''
        result = subprocess.run(["bash", "-euo", "pipefail", "-c", script, "bash", str(LAYOUT),
                                 recipe, bin_name, enabled], env=environment, capture_output=True,
                                text=True, timeout=10)
        return result, argv.read_bytes().decode().rstrip("\0").split("\0")

    def test_opt_in_conflicts_with_lifecycle_subset(self):
        base = ["--source-root", str(self.source), "--commit", "1" * 40,
                "--state-root", str(self.state), "--manifest-file", str(self.state / "manifest"),
                "--deadline-monotonic-ns", "1"]
        self.assertFalse(DRIVER.parse_args(base).paper_d1_cache)
        self.assertTrue(DRIVER.parse_args(base + ["--paper-d1-cache"]).paper_d1_cache)
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                DRIVER.parse_args(base + ["--lifecycle-subset", "--paper-d1-cache"])
        self.assertEqual(error.exception.code, 2)

    def test_cold_build_context_and_original_dockerfile(self):
        input_path = self.prepare()
        self.assertEqual({path.name for path in input_path.iterdir()}, {"rustc-wrapper"})
        self.assertEqual(stat.S_IMODE((input_path / "rustc-wrapper").stat().st_mode), 0o500)
        original = DOCKERFILE.read_text()
        generated = (self.staging / "Dockerfile").read_text()
        self.assertEqual(generated.split("FROM native-base AS builder")[0],
                         original.split("FROM native-base AS builder")[0])
        self.assertIn("from=paper-d1-input,target=/paper-d1-cache-input,ro", generated)
        self.assertIn("--builder /build/.release-build/request.json /artifact-out", generated)
        self.assertTrue(generated.endswith("FROM scratch AS artifacts\n"
                                           "COPY --from=builder /artifact-out/ /\n"))
        with self.assertRaises(ValueError):
            DRIVER.paper_d1_cache_dockerfile(original.replace("--builder", "--changed"))

    def test_bounded_seed_is_copied_only_from_sibling(self):
        (self.sibling / "cache.bin").write_bytes(b"valid input for transport")
        input_path = self.prepare()
        self.assertEqual((input_path / "cache.bin").read_bytes(), b"valid input for transport")
        self.assertEqual(stat.S_IMODE((input_path / "cache.bin").stat().st_mode), 0o600)

    def test_linked_input_is_ignored(self):
        external = self.directory / "external"
        external.write_bytes(b"out of scope")
        (self.sibling / "cache.bin").symlink_to(external)
        self.assertFalse((self.prepare() / "cache.bin").exists())

    def test_oversize_input_is_ignored(self):
        with (self.sibling / "cache.bin").open("wb") as seed:
            seed.truncate(DRIVER.PAPER_D1_CACHE_LIMIT + 1)
        self.assertFalse((self.prepare() / "cache.bin").exists())

    def test_capture_d1_and_publish_just_private_files(self):
        self.prepare()
        result, argv = self.producer("D1", "api-server", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(argv[argv.index("--file") + 1], str(self.staging / "Dockerfile"))
        self.assertEqual(argv[argv.index("--build-context") + 1],
                         f"paper-d1-input={self.staging / 'input'}")
        self.assertEqual(argv[-1], str(self.state / "context"))
        producer = self.state / "producers/D1/api-server"
        self.assertEqual(result.stdout.strip(), str(producer))
        self.assertEqual({path.name for path in producer.iterdir()}, {"original"})
        DRIVER.publish_paper_d1_cache(self.state)
        self.assertEqual({path.name for path in self.output.iterdir()}, {"cache.bin", "result"})
        self.assertEqual((self.output / "result").read_bytes(), b"miss\n")
        self.assertEqual((self.output / "cache.bin").read_bytes(), b"cache\n")
        self.assertEqual(stat.S_IMODE(self.output.stat().st_mode), 0o700)
        self.assertTrue(all(stat.S_IMODE(path.stat().st_mode) == 0o600
                            for path in self.output.iterdir()))

    def test_disabled_and_other_producers_use_original_argv(self):
        for recipe, bin_name, enabled in (("D1", "api-server", ""), ("D6", "research-worker", "1")):
            with self.subTest(recipe=recipe):
                result, argv = self.producer(recipe, bin_name, enabled)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn("--build-context", argv)
                self.assertEqual(argv[argv.index("--file") + 1],
                                 str(self.source / "deploy/build/Dockerfile.rust-artifacts"))
                self.assertIn(f"type=local,dest={self.state}/producers/.partial-{recipe}-{bin_name}-",
                              argv[argv.index("--output") + 1])

    def test_failure_propagates_and_does_not_publish_experiment_results(self):
        self.prepare()
        result, _ = self.producer("D1", "api-server", "1", status=42)
        self.assertEqual(result.returncode, 1)
        self.assertIn("producer failed", result.stderr)
        self.assertFalse(self.output.exists())

    def test_unsafe_export_falls_back_to_unavailable(self):
        private = self.staging / "export/paper-d1-cache-private"
        private.mkdir(parents=True)
        (private / "result").write_bytes(b"miss\n")
        (private / "cache.bin").symlink_to(DOCKERFILE)
        DRIVER.publish_paper_d1_cache(self.state)
        self.assertEqual((self.output / "result").read_bytes(), b"unavailable\n")
        self.assertFalse((self.output / "cache.bin").exists())

    def test_hit_exports_only_the_compiler_result(self):
        private = self.staging / "export/paper-d1-cache-private"
        private.mkdir(parents=True)
        (private / "result").write_bytes(b"hit\n")
        DRIVER.publish_paper_d1_cache(self.state)
        self.assertEqual((self.output / "result").read_bytes(), b"hit\n")
        self.assertFalse((self.output / "cache.bin").exists())

    def test_missing_wrapper_or_result_does_not_block_uncached_build(self):
        (self.source / "scripts/ops/paper_d1_rustc_cache.py").unlink()
        self.assertFalse(DRIVER.prepare_paper_d1_cache(self.source, self.state, NONCE))
        result, argv = self.producer("D1", "api-server", "")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("--build-context", argv)
        DRIVER.publish_paper_d1_cache(self.state)
        self.assertEqual((self.output / "result").read_bytes(), b"unavailable\n")


if __name__ == "__main__":
    unittest.main()

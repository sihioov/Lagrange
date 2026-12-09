import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest


WRAPPER = Path(__file__).with_name("paper_d1_rustc_cache.py").resolve()
REPOSITORY = WRAPPER.parents[2]


@unittest.skipUnless(shutil.which("rustc"), "needs the repository's Rust toolchain")
class PaperD1RustcCacheTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.app = self.root / "app"
        self.cache = self.root / "cache"
        self.registry = self.root / "registry"
        self.cargo_home = self.root / "cargo"
        self.target = self.root / "target"
        self.rustc_calls = self.root / "rustc-calls"
        self.rustc_traceparent_presence = self.root / "rustc-traceparent-presence"
        self.fail_dep_info = self.root / "fail-dep-info"
        self.driver = self.root / "wrapper"
        self.compiler = self.root / "rustc"
        self.cache.mkdir()
        (self.app / "src").mkdir(parents=True)
        (self.app / ".cargo").mkdir()
        (self.app / ".cargo/config.toml").write_text(
            '[source.crates-io]\nreplace-with = "fixture"\n[source.fixture]\n'
            f'local-registry = {json.dumps(str(self.registry))}\n'
        )
        (self.app / "Cargo.toml").write_text(
            '[package]\nname="example-cache"\nversion="0.1.0"\nedition="2024"\n'
            '[dependencies]\npolars-core="=0.54.4"\n'
        )
        (self.app / "src/lib.rs").write_text(
            'pub fn value() -> String { let (n, text) = polars_core::read(42u64); '
            'format!("{n}:{text}") }\n'
        )
        (self.app / "src/main.rs").write_text('fn main() { println!("{}", example_cache::value()); }\n')
        self.make_crate("d1-cache-leaf", "1.0.0", {"src/lib.rs": "pub const VALUE: u64 = 7;\n"})
        self.archive, checksum = self.make_crate("polars-core", "0.54.4", {
            "src/lib.rs": 'pub fn read<T: Into<u64>>(value: T) -> (u64, &\'static str) { '
            'let fallback = include_str!("input.txt"); '
            '(value.into() + d1_cache_leaf::VALUE, option_env!("D1_TEST_ENV").unwrap_or(fallback)) }\n',
            "src/input.txt": "public fallback",
        }, dependency="d1-cache-leaf")

        # The fixture runs outside rust-toolchain.toml. Bind both executables
        # to the toolchain selected in the repository before leaving it.
        sysroot = Path(subprocess.check_output(["rustc", "--print", "sysroot"], cwd=REPOSITORY,
                                             text=True).strip())
        self.cargo_bin = sysroot / "bin/cargo"
        rustc_bin = str(sysroot / "bin/rustc")
        self.compiler.write_text(
            f"#!{sys.executable}\nimport os, sys\nfrom pathlib import Path\n"
            "if 'polars_core' in sys.argv:\n"
            "    emit = next(value for value in sys.argv if value.startswith('--emit='))\n"
            f"    with Path({str(self.rustc_calls)!r}).open('a') as calls: calls.write(emit + '\\n')\n"
            f"    with Path({str(self.rustc_traceparent_presence)!r}).open('a') as traces: "
            "traces.write(('1' if 'TRACEPARENT' in os.environ else '0') + '\\n')\n"
            f"    if emit == '--emit=dep-info' and Path({str(self.fail_dep_info)!r}).exists():\n"
            "        sys.stderr.write('failed dep-info attempt\\n')\n"
            "        sys.exit(5)\n"
            f"os.execv({rustc_bin!r}, [{rustc_bin!r}, *sys.argv[1:]])\n"
        )
        self.compiler.chmod(0o700)
        self.driver.write_text(
            f"#!{sys.executable}\nimport sys\nfrom pathlib import Path\n"
            f"sys.path.insert(0, {str(WRAPPER.parent)!r})\nimport paper_d1_rustc_cache as cache\n"
            f"cache.BUILD_ROOT = Path({str(self.app)!r})\n"
            f"cache.CACHE_DIR = Path({str(self.cache)!r})\n"
            f"cache.TARGET_DIR = Path({str(self.target / 'release/deps')!r})\n"
            f"cache.REGISTRY_NAME = ''\ncache.CHECKSUM = {checksum!r}\n"
            "sys.exit(cache.main(sys.argv[1:]))\n"
        )
        self.driver.chmod(0o700)
        self.env = {name: value for name, value in os.environ.items()
                    if name.startswith("RUSTUP_")
                    or not name.startswith(("CARGO_", "RUST", "PAPER_D1_", "D1_TEST_ENV"))}
        self.env.update(CARGO_HOME=str(self.cargo_home), CARGO_TARGET_DIR=str(self.target),
                        RUSTC=str(self.compiler), PYTHONDONTWRITEBYTECODE="1")
        self.cargo("generate-lockfile", "--offline")
        self.build(wrapped=False)
        self.source = next((self.cargo_home / "registry/src").glob("*/polars-core-0.54.4"))
        archives = self.cargo_home / "registry/cache" / self.source.parent.name
        archives.mkdir(parents=True)
        shutil.copyfile(self.archive, archives / self.archive.name)

    def make_crate(self, name, version, files, dependency=None):
        archive = self.registry / f"{name}-{version}.crate"
        index = self.registry / "index" / name[:2] / name[2:4] / name
        index.parent.mkdir(parents=True)
        manifest = f'[package]\nname="{name}"\nversion="{version}"\nedition="2024"\n'
        deps = []
        if dependency:
            manifest += f'[dependencies]\n{dependency}="=1.0.0"\n'
            deps.append({"name": dependency, "req": "=1.0.0", "features": [], "optional": False,
                         "default_features": True, "target": None, "kind": "normal", "registry": None})
        with tarfile.open(archive, "w:gz") as crate:
            for path, content in (files | {"Cargo.toml": manifest}).items():
                data = content.encode()
                member = tarfile.TarInfo(f"{name}-{version}/{path}")
                member.size = len(data)
                crate.addfile(member, io.BytesIO(data))
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        index.write_text(json.dumps({"name": name, "vers": version, "deps": deps, "cksum": digest,
                                     "features": {}, "yanked": False}) + "\n")
        return archive, digest

    def cargo(self, *command, env=None):
        result = subprocess.run([self.cargo_bin, *command], cwd=self.app, env=env or self.env,
                                capture_output=True, text=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def build(self, *, wrapped=True, clean=True, changed_env=None):
        if clean and self.target.exists():
            shutil.rmtree(self.target)
        self.rustc_calls.unlink(missing_ok=True)
        self.rustc_traceparent_presence.unlink(missing_ok=True)
        (self.cache / "result").unlink(missing_ok=True)
        env = self.env.copy()
        if wrapped:
            env.update(RUSTC_WRAPPER=str(self.driver), PAPER_D1_CACHE_ID="a" * 64)
        if changed_env:
            env.update(changed_env)
        return self.cargo("build", "--release", "--package", "example-cache", "--bin", "example-cache",
                          "--locked", "--offline", "--message-format=json-render-diagnostics", "-v", env=env)

    def outputs(self):
        binary = self.target / "release/example-cache"
        outputs = [binary, *sorted((binary.parent / "deps").glob("*polars_core*"))]
        return {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in outputs}

    def assert_cache(self, status, *emits):
        result = self.cache / "result"
        self.assertTrue(result.is_file(), "wrapper did not record a fixture cache status")
        self.assertEqual(result.read_text(), status + "\n")
        self.assertEqual(self.rustc_calls.read_text().splitlines(), ["--emit=" + emit for emit in emits])

    def test_cold_warm_and_fresh_match_normal_cargo(self):
        baseline = self.outputs()
        trace_a = "00-" + "1" * 32 + "-" + "2" * 16 + "-01"
        trace_b = "00-" + "3" * 32 + "-" + "4" * 16 + "-01"
        cold_env = {"RUST_ARTIFACT_CACHE_NAMESPACE": "paper-fixture-018c09b8",
                    "TRACEPARENT": trace_a}
        warm_env = {"RUST_ARTIFACT_CACHE_NAMESPACE": "paper-fixture-db74107f",
                    "TRACEPARENT": trace_b}
        self.build(changed_env=cold_env)
        self.assert_cache("miss", "dep-info,metadata,link")
        self.assertEqual(self.rustc_traceparent_presence.read_text().splitlines(), ["0"])
        self.assertEqual(self.outputs(), baseline)
        self.assertTrue((self.cache / "cache.bin").is_file())

        self.build(changed_env=warm_env)
        self.assert_cache("hit", "dep-info")
        self.assertEqual(self.rustc_traceparent_presence.read_text().splitlines(), ["0"])
        self.assertEqual(self.outputs(), baseline)
        output = subprocess.check_output([self.target / "release/example-cache"], text=True)
        self.assertEqual(output, "49:public fallback\n")

        check = self.build(clean=False, changed_env=warm_env)
        self.assertIn("Fresh polars-core", check.stderr)
        self.assertIn("Fresh example-cache", check.stderr)
        self.assertFalse(self.rustc_calls.exists())
        self.assertFalse((self.cache / "result").exists())

    def test_changed_environment_misses(self):
        self.build()
        self.assert_cache("miss", "dep-info,metadata,link")
        self.build(changed_env={"D1_TEST_ENV": "changed"})
        self.assert_cache("miss", "dep-info,metadata,link")
        output = subprocess.check_output([self.target / "release/example-cache"], text=True)
        self.assertEqual(output, "49:changed\n")

    def test_changed_extern_misses(self):
        self.build()
        self.assert_cache("miss", "dep-info,metadata,link")
        leaf = self.source.parent / "d1-cache-leaf-1.0.0" / "src/lib.rs"
        leaf.write_text("pub const VALUE: u64 = 8;\n")
        self.build()
        self.assert_cache("miss", "dep-info,metadata,link")
        output = subprocess.check_output([self.target / "release/example-cache"], text=True)
        self.assertEqual(output, "50:public fallback\n")

    def test_invalid_seed_and_failed_dep_info_fall_back(self):
        self.build()
        self.assert_cache("miss", "dep-info,metadata,link")
        baseline = self.outputs()
        cache_bin = self.cache / "cache.bin"
        payload = cache_bin.read_bytes()
        cache_bin.write_bytes(payload[:-1] + bytes([payload[-1] ^ 0xFF]))
        self.build()
        self.assert_cache("invalid", "dep-info,metadata,link")
        self.assertEqual(cache_bin.read_bytes(), payload)

        self.fail_dep_info.touch()
        fallback = self.build()
        self.assert_cache("invalid", "dep-info", "dep-info,metadata,link")
        self.assertNotIn("failed dep-info attempt", fallback.stderr)
        self.assertEqual(self.outputs(), baseline)

    def test_unpacked_source_change_declines_caching(self):
        self.build()
        self.assert_cache("miss", "dep-info,metadata,link")
        payload = (self.cache / "cache.bin").read_bytes()
        (self.source / "src/input.txt").write_text("changed source")
        self.build(changed_env={"TRACEPARENT": "00-" + "5" * 32 + "-" + "6" * 16 + "-01"})
        self.assert_cache("unavailable", "dep-info,metadata,link")
        self.assertEqual(self.rustc_traceparent_presence.read_text().splitlines(), ["1"])
        self.assertEqual((self.cache / "cache.bin").read_bytes(), payload)
        output = subprocess.check_output([self.target / "release/example-cache"], text=True)
        self.assertEqual(output, "49:changed source\n")


if __name__ == "__main__":
    unittest.main()

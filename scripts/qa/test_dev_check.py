from __future__ import annotations

import contextlib
import copy
import errno
import hashlib
import importlib.util
import io
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any, Sequence
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "qa" / "dev-check.py"
SPEC = importlib.util.spec_from_file_location("dev_check_under_test", SCRIPT)
assert SPEC and SPEC.loader
dev_check = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = dev_check
SPEC.loader.exec_module(dev_check)


def command(args: list[str], cwd: Path, *, env: dict[str, str] | None = None) -> str:
    result = subprocess.run(
        args,
        cwd=cwd,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if result.returncode:
        raise AssertionError(f"command failed ({result.returncode}): {args[0]}")
    return result.stdout.strip()


def fake_cargo_environment(directory: Path, capture: Path) -> dict[str, str]:
    bin_dir = directory / "bin"
    bin_dir.mkdir(exist_ok=True)
    cargo = bin_dir / "cargo"
    cargo.write_text(
        "#!/bin/sh\n"
        "printf '%s\\n' \"$*\" >> \"$DEV_CHECK_CAPTURE\"\n"
        "case \"$*\" in\n"
        "  '+1.97.1 --version') echo 'cargo 1.97.1' ;;\n"
        "  '+1.97.1 clippy --version') echo 'clippy 0.1.97' ;;\n"
        "  *) exit 0 ;;\n"
        "esac\n",
        encoding="utf-8",
    )
    cargo.chmod(0o700)
    (bin_dir / "rustc").write_text("#!/bin/sh\necho 'rustc 1.97.1'\n", encoding="utf-8")
    (bin_dir / "rustfmt").write_text("#!/bin/sh\necho 'rustfmt 1.9.0'\n", encoding="utf-8")
    (bin_dir / "rustc").chmod(0o700)
    (bin_dir / "rustfmt").chmod(0o700)
    env = os.environ.copy()
    env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
    env["DEV_CHECK_CAPTURE"] = str(capture)
    return env


class TemporaryRepository:
    def __init__(self, check: dict | None = None, *, tools: dict | None = None) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="dev-check-test-")
        self.root = Path(self.temp.name)
        (self.root / "scripts" / "qa").mkdir(parents=True)
        (self.root / "src").mkdir()
        shutil.copyfile(SCRIPT, self.root / "scripts" / "qa" / "dev-check.py")
        (self.root / "src" / "input.py").write_text("value = 1\n", encoding="utf-8")
        (self.root / "Cargo.lock").write_text("lock-version = 1\n", encoding="utf-8")
        (self.root / "settings.json").write_text("{\"mode\": \"test\"}\n", encoding="utf-8")
        (self.root / "docs").mkdir()
        (self.root / "docs" / "note.md").write_text("baseline\n", encoding="utf-8")
        (self.root / "target").mkdir(mode=0o700)
        os.chmod(self.root / "target", 0o700)
        command(["git", "init", "-q"], self.root)
        command(["git", "config", "user.email", "dev-check@example.invalid"], self.root)
        command(["git", "config", "user.name", "dev-check-test"], self.root)
        self.config = {
            "schema_version": 1,
            "dispatcher_version": "test",
            "common_patterns": [],
            "path_rules": [],
            "tools": tools or {
                "git": copy.deepcopy(dev_check.load_config(ROOT)["tools"]["git"]),
                "python3": copy.deepcopy(dev_check.load_config(ROOT)["tools"]["python3"]),
            },
            "profiles": {
                "qa": {"description": "test", "fast": ["python-syntax"], "focused": [], "integration": []},
                "rust": {"description": "test", "fast": [], "focused": ["python-syntax"], "integration": []},
                "all": {"description": "test", "fast": [], "focused": [], "integration": []},
            },
            "checks": {
                "python-syntax": check or {
                    "label": "Python syntax fake",
                    "argv": [sys.executable, "-B", "-c", "import ast,pathlib,sys; ast.parse(pathlib.Path(sys.argv[1]).read_text())", "src/input.py"],
                    "cwd": ".",
                    "inputs": ["src/**/*.py", "Cargo.lock", "settings.json"],
                    "reuse": True,
                    "reuse_kind": "python-syntax",
                    "tools": ["python3"],
                    "fingerprint_env": ["DEV_CHECK_TEST_ENV"],
                    "timeout_seconds": 20,
                },
            },
            "integration_requirements": {
                "qa": {"tools": [], "paths": [], "required_env": [], "ports": [], "docker_daemon": False},
                "rust": {"tools": [], "paths": [], "required_env": [], "ports": [], "docker_daemon": False},
                "all": {"tools": [], "paths": [], "required_env": [], "ports": [], "docker_daemon": False},
            },
            "integration_plans": {"qa": [], "all": []},
        }
        self.write_config()
        command(["git", "add", "."], self.root)
        command(["git", "commit", "-qm", "baseline"], self.root)

    def write_config(self) -> None:
        (self.root / "scripts" / "qa" / "check-profiles.json").write_text(
            json.dumps(self.config, sort_keys=True, indent=2) + "\n", encoding="utf-8"
        )

    def close(self) -> None:
        self.temp.cleanup()


class DevCheckCliTests(unittest.TestCase):
    def test_help_states_defaults_and_root_independent_profile_selection(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "preflight", "--help"],
            cwd=ROOT / "apps" / "web",
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("default: HEAD", result.stdout)
        self.assertIn("default: local", result.stdout)
        self.assertIn("independent of the caller's current directory", result.stdout)

    def test_plan_is_same_from_repository_root_and_web_subdirectory(self) -> None:
        outputs: list[dict] = []
        for cwd in (ROOT, ROOT / "apps" / "web"):
            result = subprocess.run(
                [sys.executable, str(SCRIPT), "plan", "--base", "HEAD", "--format", "json"],
                cwd=cwd,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            outputs.append(json.loads(result.stdout))
        self.assertEqual(outputs[0]["changed_paths"], outputs[1]["changed_paths"])
        self.assertEqual(outputs[0]["profiles"], outputs[1]["profiles"])
        for profile in outputs[0]["checks"].values():
            for stage in profile.values():
                for check in stage:
                    self.assertEqual(check["cwd"], str(ROOT))

    def test_explicit_run_from_root_and_child_uses_same_profile_stage(self) -> None:
        repo = TemporaryRepository()
        try:
            child = repo.root / "apps" / "web"
            child.mkdir(parents=True)
            script = repo.root / "scripts" / "qa" / "dev-check.py"
            args = [sys.executable, str(script), "run", "--profile", "qa", "--stage", "fast"]
            first = subprocess.run(
                args,
                cwd=repo.root,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            second = subprocess.run(
                [*args, "--reuse"],
                cwd=child,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertIn("PASS: python-syntax", first.stdout)
            self.assertIn("REUSED: python-syntax", second.stdout)
        finally:
            repo.close()

    def test_focused_run_stops_when_prerequisite_fast_stage_fails(self) -> None:
        repo = TemporaryRepository()
        try:
            sentinel = repo.root / "focused-started"
            repo.config["profiles"]["qa"]["fast"] = ["fast-failure"]
            repo.config["profiles"]["qa"]["focused"] = ["expensive-child"]
            repo.config["checks"]["fast-failure"] = {
                "label": "fast prerequisite failure",
                "argv": [sys.executable, "-B", "-c", "raise SystemExit(7)"],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": False,
                "tools": ["python3"],
                "timeout_seconds": 10,
            }
            repo.config["checks"]["expensive-child"] = {
                "label": "must not start",
                "argv": [sys.executable, "-B", "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('started')", str(sentinel)],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": False,
                "tools": ["python3"],
                "timeout_seconds": 10,
            }
            repo.write_config()
            script = repo.root / "scripts" / "qa" / "dev-check.py"
            result = subprocess.run(
                [sys.executable, str(script), "run", "--profile", "qa", "--stage", "focused"],
                cwd=repo.root,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("FAILED: fast-failure", result.stdout)
            self.assertIn("Focused checks were not started because the fast stage failed.", result.stdout)
            self.assertFalse(sentinel.exists())
        finally:
            repo.close()

    def test_focused_run_executes_fast_before_focused_checks(self) -> None:
        repo = TemporaryRepository()
        try:
            order = repo.root / "execution-order.txt"
            child = repo.root / "apps" / "web"
            child.mkdir(parents=True)
            repo.config["profiles"]["qa"]["fast"] = ["fast-step"]
            repo.config["profiles"]["qa"]["focused"] = ["focused-step"]
            for check_id, label, step in (
                ("fast-step", "fast prerequisite", "fast"),
                ("focused-step", "focused check", "focused"),
            ):
                repo.config["checks"][check_id] = {
                    "label": label,
                    "argv": [sys.executable, "-B", "-c", "import pathlib,sys; open(sys.argv[1],'a',encoding='utf-8').write(sys.argv[2]+'\\n')", str(order), step],
                    "cwd": ".",
                    "inputs": ["src/**/*.py"],
                    "reuse": False,
                    "tools": ["python3"],
                    "timeout_seconds": 10,
                }
            repo.write_config()
            script = repo.root / "scripts" / "qa" / "dev-check.py"
            result = subprocess.run(
                [sys.executable, str(script), "run", "--profile", "qa", "--stage", "focused"],
                cwd=child,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertLess(result.stdout.index("PASS: fast-step"), result.stdout.index("PASS: focused-step"))
            self.assertEqual(order.read_text(encoding="utf-8").splitlines(), ["fast", "focused"])
        finally:
            repo.close()

    def test_nonexistent_base_is_a_specific_input_error(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "plan", "--base", "does-not-exist-xyz", "--format", "json"],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("base ref does not resolve to a commit", result.stderr)

    def test_preflight_rejects_missing_base_ref_without_fetching(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "preflight", "--profile", "qa", "--stage", "fast", "--base", "missing-preflight-ref-xyz"],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("base ref does not resolve to a commit: missing-preflight-ref-xyz", result.stderr)

    def test_only_real_workspace_packages_are_accepted(self) -> None:
        packages = {
            "api-server", "api-server-auth", "auth", "collectors", "data-go-client", "domain",
            "factor-engine", "job-queue", "kis-client", "market-data", "migration-contract",
            "opendart-client", "portfolio-model", "r5-close-custody", "result-model", "risk-gateway", "selector",
        }
        self.assertEqual(dev_check.workspace_packages(ROOT), packages)
        for package in packages:
            dev_check.validate_package("rust", "focused", package, ROOT)
        with self.assertRaisesRegex(dev_check.InputError, "not a Cargo workspace package"):
            dev_check.validate_package("rust", "focused", "not-a-member", ROOT)
        with self.assertRaisesRegex(dev_check.InputError, "supported only"):
            dev_check.validate_package("web", "focused", "domain", ROOT)

    def test_workspace_package_parser_ignores_toml_11_outside_package_table(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-toml11-") as temp:
            root = Path(temp)
            package_dir = root / "crates" / "toml11-package"
            package_dir.mkdir(parents=True)
            (root / "Cargo.toml").write_text(
                '[workspace]\nmembers = ["crates/toml11-package"]\n', encoding="utf-8"
            )
            manifest = package_dir / "Cargo.toml"
            source = (
                '[package]\nname = "toml11-package"\nversion = "0.1.0"\nedition = "2024"\n'
                '[dependencies]\nexample = {\n  version = "1",\n  features = ["fixture"],\n}\n'
            )
            manifest.write_text(source, encoding="utf-8")
            with self.assertRaises(dev_check.tomllib.TOMLDecodeError):
                dev_check.tomllib.loads(source)
            self.assertEqual(dev_check.workspace_packages(root), {"toml11-package"})

    def test_integration_run_only_prints_hosted_commands_and_prerequisites(self) -> None:
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "run", "--profile", "db", "--stage", "integration"],
            cwd=ROOT / "apps" / "web",
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("INTEGRATION PLAN ONLY", result.stdout)
        self.assertIn("bash deploy/db/integration-validation/validate.sh --evidence-dir", result.stdout)
        self.assertIn("ports 55432, 55433, and 55434", result.stdout)
        self.assertNotIn("integration passed", result.stdout.lower())

    def test_api_server_focused_run_and_preflight_route_before_any_cargo_start(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-api-server-route-") as temp:
            directory = Path(temp)
            runtime = directory / "runtime"
            runtime.mkdir(mode=0o700)
            capture = directory / "cargo-starts"
            env = fake_cargo_environment(directory, capture)
            for subcommand in ("run", "preflight"):
                with self.subTest(subcommand=subcommand):
                    capture.write_text("", encoding="utf-8")
                    result = subprocess.run(
                        [
                            sys.executable,
                            str(SCRIPT),
                            subcommand,
                            "--profile",
                            "rust",
                            "--stage",
                            "focused",
                            "--package",
                            "api-server",
                            "--heavy-lock-dir",
                            str(runtime),
                        ],
                        cwd=ROOT,
                        env=env,
                        text=True,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,
                        check=False,
                    )
                    starts = capture.read_text(encoding="utf-8").splitlines()
                    self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                    self.assertEqual(starts, [])
                    combined = result.stdout + result.stderr
                    self.assertIn("api-server", combined)
                    self.assertIn("workspace-tests", combined)
                    self.assertNotIn("INTEGRATION PLAN ONLY", combined)
                    if subcommand == "preflight":
                        self.assertIn("PREFLIGHT BLOCKED", result.stdout)

            capture.write_text("", encoding="utf-8")
            clippy = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "preflight",
                    "--profile",
                    "rust",
                    "--stage",
                    "focused",
                    "--package",
                    "api-server",
                    "--check-id",
                    "cargo-clippy-workspace",
                    "--heavy-lock-dir",
                    str(runtime),
                ],
                cwd=ROOT,
                env=env,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            starts = capture.read_text(encoding="utf-8").splitlines()
            self.assertEqual(clippy.returncode, 0, clippy.stdout + clippy.stderr)
            self.assertIn("PREFLIGHT READY", clippy.stdout)
            self.assertEqual(starts, ["+1.97.1 --version", "+1.97.1 clippy --version"])


class FocusedExecutionPolicyTests(unittest.TestCase):
    def test_broad_focus_and_integration_do_not_start_fake_children(self) -> None:
        repo = TemporaryRepository()
        try:
            sentinel = repo.root / "must-not-start"
            repo.config["checks"]["expensive"] = {
                "argv": [sys.executable, "-B", "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).touch()", str(sentinel)],
                "inputs": ["src/**/*.py"], "tools": [], "cwd": ".", "reuse": False,
            }
            repo.config["profiles"]["all"]["focused"] = ["expensive"]
            repo.config["profiles"]["rust"]["focused"] = ["expensive"]
            repo.config["integration_plans"]["all"] = [{"job": "hosted", "commands": ["required hosted command"], "prerequisites": []}]
            repo.write_config()
            script = repo.root / "scripts/qa/dev-check.py"
            for profile, stage, expected_exit in (("all", "focused", 2), ("rust", "focused", 2), ("all", "integration", 0)):
                result = subprocess.run([sys.executable, "-B", str(script), "run", "--profile", profile, "--stage", stage], capture_output=True, text=True, timeout=5)
                self.assertEqual(result.returncode, expected_exit, result.stderr)
                self.assertIn("INTEGRATION PLAN ONLY", result.stdout)
                self.assertFalse(sentinel.exists())
            with self.assertRaisesRegex(dev_check.InputError, "hosted plan-only"):
                dev_check.run_profile(repo.root, repo.config, "all", "focused")
            with self.assertRaisesRegex(dev_check.InputError, "explicit --package"):
                dev_check.run_profile(repo.root, repo.config, "rust", "focused")
        finally:
            repo.close()

    def test_web_build_and_browser_remain_in_hosted_plan(self) -> None:
        config = dev_check.load_config(ROOT)
        self.assertEqual(config["profiles"]["web"]["focused"], ["web-openapi", "web-test"])
        self.assertEqual(config["profiles"]["web"]["integration"], ["web-build", "web-e2e"])
        plan = dev_check.render_integration_plan(config, "web")
        self.assertIn("npm run build --workspace @lagrange/web", plan)
        self.assertIn("bash scripts/qa/candidate-web-e2e.sh", plan)

    def test_small_package_prerequisite_map_keeps_domain_pure(self) -> None:
        config = dev_check.load_config(ROOT)
        ids = config["profiles"]["rust"]["focused"]
        domain = dev_check.requirement_context(config, "rust", "focused", ids, "domain")
        self.assertEqual(domain["paths"], [])
        self.assertEqual(domain["required_env"], [])
        self.assertEqual(domain["ports"], [])
        self.assertNotIn("python3", domain["tools"])
        for package in ("job-queue", "api-server", "collectors", "result-model", "migration-contract"):
            req = dev_check.requirement_context(config, "rust", "focused", ids, package)
            self.assertEqual(req["required_env"], ["DATABASE_URL", "LAGRANGE_QA_DB_PORT"])
            self.assertEqual(req["ports"][0]["mode"], "reachable-endpoint")
            self.assertTrue(config["rust_package_prerequisites"][package]["source_evidence"])
        market = dev_check.requirement_context(config, "rust", "focused", ids, "market-data")
        self.assertEqual(market["ports"], [])
        self.assertIn("data/phase0/curated/bars/market=kr", market["paths"])
        self.assertEqual(dev_check.requirement_context(config, "rust", "focused", ids, "result-model")["paths"], [])
        fixture_url = (ROOT / "crates/job-queue/tests/intraday_quotes_support/mod.rs").read_text().split('pub const QA_DATABASE_URL: &str = "', 1)[1].split('"', 1)[0]
        for package in ("job-queue", "api-server"):
            self.assertEqual(config["rust_package_prerequisites"][package]["database_url_exact"], fixture_url)

    def test_existing_disposable_endpoint_is_probed_without_free_port_bind(self) -> None:
        config = copy.deepcopy(dev_check.load_config(ROOT))
        config["checks"]["cargo-test-workspace"]["tools"] = []
        config["checks"]["cargo-test-workspace"]["pin_manifest"] = False
        values = {"GITHUB_ACTIONS": "true", "DATABASE_URL": "postgres://fixture:fixture@127.0.0.1:55438/postgres", "LAGRANGE_QA_DB_PORT": "55438"}
        with mock.patch.dict(os.environ, values), mock.patch.object(dev_check, "tool_version", return_value={"ok": True, "name": "git", "path": "/fake/git", "version": "2.50"}), mock.patch.object(dev_check, "safe_output_parent", return_value=[]):
            with mock.patch.object(dev_check.socket, "create_connection") as connect:
                report = dev_check.preflight_profile(ROOT, config, "rust", "focused", "ci", "collectors", check_ids_override=["cargo-test-workspace"], port_bind=lambda _: self.fail("must not bind an existing DB startup port"))
                self.assertEqual(report["status"], "READY", report["errors"])
                connect.assert_called_once_with(("127.0.0.1", 55438), timeout=1)
            with mock.patch.object(dev_check.socket, "create_connection", side_effect=ConnectionRefusedError(errno.ECONNREFUSED, "fixture")):
                report = dev_check.preflight_profile(ROOT, config, "rust", "focused", "ci", "collectors", check_ids_override=["cargo-test-workspace"])
                self.assertEqual(report["status"], "BLOCKED")
                self.assertIn("ECONNREFUSED", " ".join(report["errors"]))
            config["rust_package_prerequisites"]["collectors"]["database_url_exact"] = values["DATABASE_URL"]
            wrong_url = "postgres://wrong:PRIVATE_SENTINEL@127.0.0.1:55438/postgres"
            with mock.patch.dict(os.environ, {"DATABASE_URL": wrong_url}), mock.patch.object(dev_check.socket, "create_connection") as connect:
                report = dev_check.preflight_profile(ROOT, config, "rust", "focused", "ci", "collectors", check_ids_override=["cargo-test-workspace"])
                self.assertEqual(report["status"], "BLOCKED")
                self.assertNotIn("PRIVATE_SENTINEL", json.dumps(report))
                connect.assert_not_called()

    def test_local_cargo_focus_executes_probed_pin_under_ambient_override(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-focused-cargo-") as temp:
            outer = Path(temp)
            bin_dir = outer / "bin"
            bin_dir.mkdir()
            (bin_dir / "git").symlink_to(shutil.which("git"))
            capture = outer / "invocations"
            cargo = bin_dir / "cargo"
            cargo.write_text(
                '#!/bin/sh\n'
                'if [ "$1" = "+1.97.1" ] && [ "$2" = "--version" ]; then echo "cargo 1.97.1"; exit 0; fi\n'
                'if [ "$1" = "+1.97.1" ] && [ "$2" = "clippy" ] && [ "$3" = "--version" ]; then echo "clippy 0.1.97"; exit 0; fi\n'
                'printf "%s|%s|%s\\n" "$*" "$RUSTUP_AUTO_INSTALL" "$CARGO_BUILD_JOBS" >> "$DEV_CHECK_CAPTURE"\n'
                '[ "$1" = "+1.97.1" ] && [ "$RUSTUP_AUTO_INSTALL" = 0 ] && [ "$CARGO_BUILD_JOBS" = 2 ]\n'
            )
            cargo.chmod(0o700)
            rustc = bin_dir / "rustc"
            rustc.write_text('#!/bin/sh\n[ "$1" = "+1.97.1" ] && echo "rustc 1.97.1"\n')
            rustc.chmod(0o700)
            config = dev_check.load_config(ROOT)
            repo = TemporaryRepository(tools={name: copy.deepcopy(config["tools"][name]) for name in ("git", "cargo", "cargo-clippy", "rustc")})
            try:
                (repo.root / "Cargo.toml").write_text('[workspace]\nmembers = ["crates/domain"]\n')
                package_root = repo.root / "crates/domain"
                package_root.mkdir(parents=True)
                (package_root / "Cargo.toml").write_text('[package]\nname = "domain"\nversion = "0.1.0"\n')
                ids = ["cargo-clippy-workspace", "cargo-test-workspace"]
                repo.config["profiles"]["rust"]["focused"] = ids
                for name in ids:
                    check = copy.deepcopy(config["checks"][name])
                    check["pin_manifest"] = False
                    check["inputs"] = ["src/**/*.py"]
                    repo.config["checks"][name] = check
                repo.write_config()
                with mock.patch.dict(os.environ, {"PATH": str(bin_dir), "RUSTUP_TOOLCHAIN": "unrelated-override", "CARGO_BUILD_JOBS": "19", "GITHUB_ACTIONS": "false", "DEV_CHECK_CAPTURE": str(capture)}):
                    for environment in ("local", "ci"):
                        status, report = dev_check.run_profile(repo.root, repo.config, "rust", "focused", environment=environment, package="domain", heavy_lock_dir=outer)
                        self.assertEqual(status, 0, report)
                        self.assertTrue(all(result["environment_facts"]["CARGO_BUILD_JOBS"]["value"] == "2" for result in report["results"]))
                lines = capture.read_text().splitlines()
                self.assertEqual(len(lines), 4)
                self.assertTrue(all(line.startswith("+1.97.1 ") and line.endswith("|0|2") for line in lines))
                self.assertTrue(all(result["argv"][:2] == ["cargo", "+1.97.1"] for result in report["results"]))
            finally:
                repo.close()


class HeavySlotTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux advisory lock")
    def test_shared_slot_resolves_implicit_package_from_candidate_checkout_cwd(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-candidate-worktree-") as temp:
            directory = Path(temp)
            checkout = directory / "candidate"
            package = checkout / "crates" / "api-server"
            package.mkdir(parents=True)
            (checkout / "Cargo.toml").write_text(
                '[workspace]\nmembers = ["crates/api-server"]\n',
                encoding="utf-8",
            )
            (package / "Cargo.toml").write_text(
                '[package]\nname = "api-server"\nversion = "0.1.0"\n',
                encoding="utf-8",
            )
            runtime = directory / "runtime"
            runtime.mkdir(mode=0o700)
            capture = directory / "cargo-starts"
            env = fake_cargo_environment(directory, capture)
            commands = [
                (["cargo", "test", "--lib", "--no-run"], package),
                (["cargo", "test", "--workspace", "--lib"], checkout),
            ]
            for argv, cwd in commands:
                with self.assertRaisesRegex(dev_check.InputError, "workspace-tests"):
                    dev_check.run_child_with_heavy_slot(
                        argv,
                        cwd=cwd,
                        env=env,
                        lock_directory=runtime,
                    )
            self.assertFalse(capture.exists())
            self.assertFalse((runtime / "lagrange-dev-check-heavy.lock").exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux advisory lock")
    def test_api_server_full_test_shapes_are_blocked_before_slot_or_fake_cargo(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-api-server-heavy-") as temp:
            directory = Path(temp)
            runtime = directory / "runtime"
            runtime.mkdir(mode=0o700)
            capture = directory / "cargo-starts"
            env = fake_cargo_environment(directory, capture)
            outside_cwd = directory / "outside"
            outside_cwd.mkdir()
            commands = [
                (["cargo", "test", "-p", "api-server", "--lib", "--no-run"], ROOT),
                (["cargo", "+1.97.1", "test", "--package", "api-server", "--lib", "--no-run", "unit_name"], ROOT),
                (["cargo", "test", "--package=api-server", "--no-run", "--", "unit_name"], ROOT),
                (["cargo", "+1.97.1", "test", "-papi-server", "--lib", "--no-run"], outside_cwd),
                (["cargo", "test", "--package=api-*", "--lib"], outside_cwd),
                (["cargo", "test", "--package", "api-server"], ROOT),
                (["cargo", "--locked", "test", "-p", "api-server"], ROOT),
                (["cargo", "-vv", "test", "-p", "api-server", "--lib", "--no-run"], outside_cwd),
                (["cargo", "test", "-p", "api-server:0.1.0", "--lib", "--no-run"], outside_cwd),
                (["cargo", "test", "-p", (ROOT / "crates/api-server").as_uri(), "--lib"], outside_cwd),
                (["cargo", "test", "-vpapi-server", "--benches", "--no-run"], outside_cwd),
                (["cargo", "test", "-vp", "api-server", "--lib"], outside_cwd),
                (["cargo", "t", "--package", "api-server", "--tests"], ROOT),
                (["cargo", "test", "--workspace", "--all-targets"], ROOT),
                (["cargo", "+1.97.1", "test", "-p", "api-server", "--test", "focused", "--lib"], ROOT),
                (["cargo", "test", "--manifest-path", str(ROOT / "crates/api-server/Cargo.toml")], ROOT),
                (["cargo", "test", "--manifest-path", str(ROOT / "Cargo.toml")], ROOT),
                (["cargo", "test"], ROOT),
                (["cargo", "t"], ROOT / "crates/api-server"),
            ]
            outcomes = []
            for argv, cwd in commands:
                try:
                    result = dev_check.run_child_with_heavy_slot(
                        argv,
                        cwd=cwd,
                        env=env,
                        lock_directory=runtime,
                    )
                except dev_check.InputError as exc:
                    outcomes.append(str(exc))
                else:
                    outcomes.append(f"started fake child with exit {result.returncode}")
            self.assertEqual(len(outcomes), len(commands))
            self.assertTrue(all("workspace-tests" in outcome for outcome in outcomes), outcomes)
            self.assertEqual(capture.read_text(encoding="utf-8").splitlines() if capture.exists() else [], [])
            self.assertFalse((runtime / "lagrange-dev-check-heavy.lock").exists())

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux advisory lock")
    def test_narrow_api_server_target_and_other_package_start_one_fake_child_each(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-api-server-narrow-") as temp:
            directory = Path(temp)
            runtime = directory / "runtime"
            runtime.mkdir(mode=0o700)
            capture = directory / "cargo-starts"
            env = fake_cargo_environment(directory, capture)
            commands = [
                (["cargo", "+1.97.1", "test", "--package=api-server", "--test", "http_owner_equity_v2_chart"], ROOT),
                (["cargo", "test", "-p", "domain", "--lib", "--no-run"], ROOT),
                (["cargo", "test", "--test", "focused", "--", "--lib"], ROOT),
                (["cargo", "test"], ROOT / "crates/domain"),
                (["cargo", "test", "--workspace", "--exclude", "api-server", "--tests"], ROOT),
            ]
            for argv, cwd in commands:
                result = dev_check.run_child_with_heavy_slot(
                    argv,
                    cwd=cwd,
                    env=env,
                    lock_directory=runtime,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
            starts = capture.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(starts), len(commands), starts)
            self.assertIn("--test http_owner_equity_v2_chart", starts[0])
            self.assertIn("-p domain --lib --no-run", starts[1])

    def test_api_server_full_test_preflight_stops_before_tool_version_probes(self) -> None:
        config = dev_check.load_config(ROOT)
        with tempfile.TemporaryDirectory(prefix="dev-check-api-server-preflight-") as temp:
            runtime = Path(temp)
            with mock.patch.object(dev_check, "tool_version") as tool_version:
                report = dev_check.preflight_profile(
                    ROOT,
                    config,
                    "rust",
                    "focused",
                    "local",
                    "api-server",
                    heavy_lock_dir=runtime,
                )
            self.assertEqual(report["status"], "BLOCKED")
            self.assertIn("api-server", report["errors"][0])
            self.assertIn("workspace-tests", report["errors"][0])
            tool_version.assert_not_called()

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux advisory lock")
    def test_conflicting_child_never_starts_first_is_reaped_and_slot_reacquires(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-shared-slot-") as temp:
            directory = Path(temp)
            started, release, finished, second, third = [directory / name for name in ("started", "release", "finished", "second", "third")]
            results, errors = [], []
            child = [sys.executable, "-B", "-c", "import os,pathlib,sys,time; start,release,end=map(pathlib.Path,sys.argv[1:]); start.write_text(str(os.getpid())); deadline=time.monotonic()+4;\nwhile not release.exists() and time.monotonic()<deadline: time.sleep(.02)\nend.write_text('finished')", str(started), str(release), str(finished)]
            def first():
                try:
                    results.append(dev_check.run_child_with_heavy_slot(child, cwd=directory, env=os.environ.copy(), lock_directory=directory))
                except BaseException as exc:
                    errors.append(exc)
            thread = threading.Thread(target=first)
            thread.start()
            try:
                deadline = time.monotonic() + 3
                while not started.exists() and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertTrue(started.exists(), errors)
                inode = (directory / "lagrange-dev-check-heavy.lock").stat().st_ino
                fake = [sys.executable, "-B", "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).touch()", str(second)]
                with self.assertRaises(dev_check.HeavySlotBusy):
                    dev_check.run_child_with_heavy_slot(fake, cwd=directory, env=os.environ.copy(), lock_directory=directory)
                self.assertFalse(second.exists())
            finally:
                release.touch()
                thread.join(timeout=5)
            self.assertFalse(thread.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(results[0].returncode, 0)
            self.assertTrue(finished.exists())
            with self.assertRaises(ChildProcessError):
                os.waitpid(int(started.read_text()), os.WNOHANG)
            fake[-1] = str(third)
            self.assertEqual(dev_check.run_child_with_heavy_slot(fake, cwd=directory, env=os.environ.copy(), lock_directory=directory).returncode, 0)
            self.assertTrue(third.exists())
            self.assertEqual((directory / "lagrange-dev-check-heavy.lock").stat().st_ino, inode)

    def test_private_location_rejects_symlinks_and_permissions_without_repair(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-lock-location-") as temp:
            root = Path(temp)
            public = root / "public"
            public.mkdir(mode=0o755)
            public.chmod(0o755)
            with self.assertRaisesRegex(dev_check.InputError, "0700"):
                dev_check.heavy_lock_directory(public)
            self.assertEqual(stat_mode(public)[1], 0o755)
            alias = root / "alias"
            alias.symlink_to(root, target_is_directory=True)
            with self.assertRaisesRegex(dev_check.InputError, "symlink"):
                dev_check.heavy_lock_directory(alias)
            with mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": str(root)}):
                self.assertEqual(dev_check.heavy_lock_directory(), root)
            with mock.patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}):
                self.assertTrue(dev_check.local_heavy_execution("ci"))

    def test_interrupt_waits_for_owned_child_before_releasing_lock(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-lock-interrupt-") as temp:
            directory = Path(temp)
            child = mock.Mock(returncode=0)
            calls = 0
            def communicate():
                nonlocal calls
                calls += 1
                with self.assertRaises(dev_check.HeavySlotBusy):
                    with dev_check.HeavySlot(directory):
                        pass
                if calls == 1:
                    raise KeyboardInterrupt
                return "finished", ""
            child.communicate.side_effect = communicate
            with mock.patch.object(dev_check, "_repository_common_id", return_value="a" * 64):
                with mock.patch.object(dev_check.subprocess, "Popen", return_value=child) as popen:
                    with self.assertRaises(KeyboardInterrupt):
                        dev_check.run_child_with_heavy_slot(["fake"], cwd=directory, env={}, lock_directory=directory)
            self.assertEqual(calls, 2)
            self.assertNotIn("timeout", popen.call_args.kwargs)
            self.assertEqual(len(popen.call_args.kwargs["pass_fds"]), 1)
            child.kill.assert_not_called()
            with dev_check.HeavySlot(directory):
                pass


class HeavyQuarantineTests(unittest.TestCase):
    boot_id = "11111111-1111-4111-8111-111111111111"

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="dev-check-quarantine-")
        self.parent = Path(self.temp.name)
        self.repo = self.parent / "repository"
        self.repo.mkdir()
        (self.repo / "Cargo.toml").write_text(
            '[workspace]\nmembers = ["crates/domain", "crates/other"]\n', encoding="utf-8"
        )
        package = self.repo / "crates" / "domain"
        package.mkdir(parents=True)
        (package / "Cargo.toml").write_text(
            '[package]\nname = "domain"\nversion = "0.1.0"\n', encoding="utf-8"
        )
        other_package = self.repo / "crates" / "other"
        other_package.mkdir(parents=True)
        (other_package / "Cargo.toml").write_text(
            '[package]\nname = "other"\nversion = "0.1.0"\n', encoding="utf-8"
        )
        command(["git", "init", "-q"], self.repo)
        command(["git", "config", "user.email", "qa@example.invalid"], self.repo)
        command(["git", "config", "user.name", "qa-test"], self.repo)
        command(["git", "add", "."], self.repo)
        command(["git", "commit", "-qm", "fixture"], self.repo)

        self.runtime = self.parent / "runtime"
        self.runtime.mkdir(mode=0o700)
        self.runtime.chmod(0o700)
        self.bin_dir = self.parent / "bin"
        self.bin_dir.mkdir()
        self.starts = self.parent / "cargo-starts"
        self.victim = self.parent / "victim"
        self.event_time = self.parent / "event-time"
        self.ready = self.parent / "ready"
        self.release = self.parent / "release"
        cargo = self.bin_dir / "cargo"
        cargo.write_text(
            f"#!{sys.executable}\n"
            "import os, pathlib, signal, subprocess, sys, time\n"
            "pathlib.Path(os.environ['CARGO_STARTS']).open('a').write('start\\n')\n"
            "mode = os.environ.get('FAKE_CARGO_MODE', 'success')\n"
            "if mode in {'compiler-oom', 'compiler-oom-quiet'}:\n"
            "    code = \"import os,pathlib,time; s=pathlib.Path('/proc/self/stat').read_text(); t=s[s.rfind(')')+2:].split()[19]; pathlib.Path(os.environ['VICTIM_FILE']).write_text(str(os.getpid())+' '+t); time.sleep(10)\"\n"
            "    child = subprocess.Popen([sys.executable, '-c', code], env=os.environ.copy())\n"
            "    deadline = time.monotonic() + 5\n"
            "    while not pathlib.Path(os.environ['VICTIM_FILE']).exists() and time.monotonic() < deadline: time.sleep(.01)\n"
            "    time.sleep(.45)\n"
            "    child.kill(); child.wait()\n"
            "    pathlib.Path(os.environ['EVENT_TIME_FILE']).write_text(str(time.monotonic()))\n"
            "    print('private-stdout-sentinel')\n"
            "    if mode == 'compiler-oom': print('rustc failed (signal: 9, SIGKILL: kill) private-stderr-sentinel', file=sys.stderr)\n"
            "    else: print('cargo returned an ordinary-looking failure', file=sys.stderr)\n"
            "    raise SystemExit(101)\n"
            "if mode == 'exit137': raise SystemExit(137)\n"
            "if mode == 'compiler-error':\n"
            "    subprocess.run([sys.executable, '-c', 'import time; time.sleep(.35)'])\n"
            "    print('error[E0308]: mismatched types', file=sys.stderr)\n"
            "    raise SystemExit(101)\n"
            "if mode == 'self-kill':\n"
            "    pathlib.Path(os.environ['VICTIM_FILE']).write_text(str(os.getpid()))\n"
            "    pathlib.Path(os.environ['READY_FILE']).touch()\n"
            "    deadline = time.monotonic() + 5\n"
            "    if os.environ.get('WAIT_FOR_RELEASE') == '1':\n"
            "        while not pathlib.Path(os.environ['RELEASE_FILE']).exists() and time.monotonic() < deadline: time.sleep(.01)\n"
            "    else: time.sleep(.35)\n"
            "    pathlib.Path(os.environ['EVENT_TIME_FILE']).write_text(str(time.monotonic()))\n"
            "    os.kill(os.getpid(), signal.SIGKILL)\n"
            "if mode == 'ordinary':\n"
            "    print('ordinary compile failure private-ordinary-sentinel', file=sys.stderr)\n"
            "    raise SystemExit(1)\n"
            "if mode == 'wait':\n"
            "    pathlib.Path(os.environ['READY_FILE']).touch()\n"
            "    while not pathlib.Path(os.environ['RELEASE_FILE']).exists(): time.sleep(.01)\n"
            "",
            encoding="utf-8",
        )
        cargo.chmod(0o700)
        self.env = os.environ.copy()
        self.env.update(
            {
                "PATH": f"{self.bin_dir}{os.pathsep}{self.env.get('PATH', os.defpath)}",
                "CARGO_STARTS": str(self.starts),
                "VICTIM_FILE": str(self.victim),
                "EVENT_TIME_FILE": str(self.event_time),
                "READY_FILE": str(self.ready),
                "RELEASE_FILE": str(self.release),
                "FAKE_BOOT_ID": self.boot_id,
                "JOURNAL_MODE": "empty",
            }
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def journal_payload(self, mode: str, *, end_monotonic: float) -> bytes:
        if mode == "unavailable":
            raise OSError("journal unavailable")
        if mode == "empty":
            return b""
        if mode == "delayed":
            count_path = self.parent / "journal-count"
            count = int(count_path.read_text() or "0") if count_path.exists() else 0
            count_path.write_text(str(count + 1), encoding="ascii")
            if count == 0:
                return b""
            mode = "match"
        pid = int(self.victim.read_text(encoding="ascii").split()[0])
        source_time = float(self.event_time.read_text(encoding="ascii"))
        if mode == "unrelated":
            pid += 100000
        elif mode == "after-completion":
            source_time = end_monotonic + 1.0
        message = f"Out of memory: Killed process {pid} (rustc) private-journal-sentinel" if mode == "missing-source-time" else f"[{source_time:.6f}] Out of memory: Killed process {pid} (rustc) private-journal-sentinel"
        record = {
            "_BOOT_ID": self.boot_id.replace("-", ""),
            "__REALTIME_TIMESTAMP": str(int(time.time() * 1_000_000)),
            "__MONOTONIC_TIMESTAMP": str(int(time.monotonic() * 1_000_000)),
            "MESSAGE": message,
        }
        if mode != "missing-source-time":
            record["_SOURCE_MONOTONIC_TIMESTAMP"] = str(int(source_time * 1_000_000))
        return (json.dumps(record) + "\n").encode("utf-8")

    def install_test_journal(self, mode: str) -> Any:
        return mock.patch.object(
            dev_check,
            "read_kernel_journal",
            create=True,
            side_effect=lambda _start, _end, _start_mono, end_mono, _boot: self.journal_payload(
                mode, end_monotonic=end_mono
            ),
        )

    def invoke_helper(
        self,
        cwd: Path,
        cargo_args: Sequence[str],
        *,
        env: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        source = r'''
import json, os, runpy, sys
from pathlib import Path
d = runpy.run_path(sys.argv[1])
module_globals = d["run_child_with_heavy_slot"].__globals__
module_globals["_current_boot_id"] = lambda: os.environ["FAKE_BOOT_ID"]
def journal(start, end, start_mono, end_mono, boot):
    if os.environ.get("JOURNAL_MODE") == "unavailable":
        raise OSError("journal unavailable")
    if os.environ.get("JOURNAL_MODE") == "empty":
        return b""
    mode = os.environ.get("JOURNAL_MODE")
    counter = Path(os.environ["JOURNAL_COUNTER"])
    if mode == "delayed":
        count = int(counter.read_text()) if counter.exists() else 0
        counter.write_text(str(count + 1))
        if count == 0:
            return b""
    pid = int(Path(os.environ["VICTIM_FILE"]).read_text().split()[0])
    event_time = float(Path(os.environ["EVENT_TIME_FILE"]).read_text())
    if mode == "unrelated":
        pid += 100000
    if mode == "after-completion":
        event_time = end_mono + 1.0
    row = {"_BOOT_ID": boot.replace("-", ""), "__REALTIME_TIMESTAMP": str(int(__import__("time").time()*1000000)),
           "__MONOTONIC_TIMESTAMP": str(int(__import__("time").monotonic()*1000000)),
           "MESSAGE": f"[{event_time:.6f}] Out of memory: Killed process {pid} (rustc) private-journal-sentinel"}
    return (json.dumps(row) + "\n").encode()
module_globals["read_kernel_journal"] = journal
try:
    p = d["run_child_with_heavy_slot"](["cargo", *sys.argv[4:]], cwd=Path(sys.argv[2]),
        env=dict(os.environ), lock_directory=Path(sys.argv[3]))
    print(json.dumps({"returncode": p.returncode}))
except d["InputError"] as exc:
    print(json.dumps({"blocked": True, "reason": str(exc)}))
'''
        invocation_env = dict(env or self.env)
        invocation_env["JOURNAL_COUNTER"] = str(self.parent / "journal-count")
        result = subprocess.run(
            [sys.executable, "-c", source, str(SCRIPT), str(cwd), str(self.runtime), *cargo_args],
            cwd=cwd,
            env=invocation_env,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def run_local(
        self,
        cargo_args: Sequence[str],
        *,
        mode: str,
        journal: str = "empty",
        cwd: Path | None = None,
        env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        effective = dict(env or self.env)
        effective["FAKE_CARGO_MODE"] = mode
        with mock.patch.object(dev_check, "_current_boot_id", return_value=self.boot_id, create=True):
            with self.install_test_journal(journal):
                return dev_check.run_child_with_heavy_slot(
                    ["cargo", *cargo_args],
                    cwd=cwd or self.repo,
                    env=effective,
                    lock_directory=self.runtime,
                )

    def state(self) -> dict[str, Any]:
        return json.loads((self.runtime / "lagrange-dev-check-heavy-state.json").read_text(encoding="utf-8"))

    def start_count(self) -> int:
        return len(self.starts.read_text(encoding="utf-8").splitlines()) if self.starts.exists() else 0

    def test_scope_normalizes_cargo_package_and_target_spellings(self) -> None:
        spellings = [
            ["cargo", "test", "-p", "domain", "--test=focused"],
            ["cargo", "test", "--package=domain:0.1.0", "--test", "focused"],
            ["cargo", "test", "-p", "domain@0.1.0", "--test", "focused"],
            ["cargo", "test", "-p", "domain", "--test", "focused", "--target-dir", "/tmp/target-a"],
            ["cargo", "test", "-p", "domain", "--test", "focused", "--target-dir=/tmp/target-b"],
        ]
        scopes = [dev_check.heavy_scope_for_command(argv, self.repo) for argv in spellings]
        self.assertEqual(len({scope.scope_id for scope in scopes}), 1)

        package_scope = dev_check.heavy_scope_for_command(
            ["cargo", "test", "-p", "domain", "--lib"], self.repo
        )
        workspace_without_domain = dev_check.heavy_scope_for_command(
            ["cargo", "test", "--workspace", "--exclude", "domain", "--lib"], self.repo
        )
        self.assertFalse(dev_check.heavy_scope_blocks_retry(package_scope, workspace_without_domain))

    def test_default_failure_blocks_equivalent_profile_and_allows_named_target(self) -> None:
        args = ["test", "-p", "domain"]
        self.assertEqual(self.run_local(args, mode="self-kill").returncode, -9)
        with self.assertRaises(dev_check.InputError):
            self.run_local([*args, "--profile=test", "filter"], mode="success")
        self.assertEqual(self.start_count(), 1)
        self.assertEqual(self.run_local([*args, "--test", "one"], mode="success").returncode, 0)
        self.assertEqual(self.start_count(), 2)

    def test_python_retry_distinguishes_a_file_and_other_checks(self) -> None:
        def scope(*args):
            return dev_check.heavy_scope_for_command(list(args), self.repo)
        suite = scope("uv", "run", "pytest", "tests/")
        self.assertTrue(dev_check.heavy_scope_blocks_retry(suite, scope("pytest", "-q")))
        file = scope("uv", "run", "pytest", "tests/one.py")
        self.assertFalse(dev_check.heavy_scope_blocks_retry(suite, file))
        self.assertTrue(dev_check.heavy_scope_blocks_retry(file, suite))
        self.assertTrue(dev_check.heavy_scope_blocks_retry(file, scope("pytest", "./tests/one.py")))
        self.assertFalse(dev_check.heavy_scope_blocks_retry(suite, scope("npm", "test", "--workspace", "@lagrange/web")))

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux procfs and advisory lock")
    def test_equivalent_retry_from_second_process_and_worktree_is_blocked(self) -> None:
        second = self.parent / "candidate"
        command(["git", "worktree", "add", "--detach", "-q", str(second), "HEAD"], self.repo)
        (second / "candidate.txt").write_text("different candidate\n", encoding="utf-8")
        command(["git", "add", "candidate.txt"], second)
        command(
            ["git", "-c", "user.name=candidate", "-c", "user.email=candidate@example.invalid", "commit", "-qm", "different head"],
            second,
        )
        self.assertNotEqual(command(["git", "rev-parse", "HEAD"], self.repo), command(["git", "rev-parse", "HEAD"], second))
        first_env = dict(self.env, FAKE_CARGO_MODE="compiler-oom", JOURNAL_MODE="match", CARGO_TARGET_DIR=str(self.parent / "target-one"), SECRET_VALUE="private-env-sentinel")
        first = self.invoke_helper(
            self.repo,
            ["test", "--workspace", "--lib", "--no-run", "--config=private-argv-sentinel"],
            env=first_env,
        )
        self.assertEqual(first, {"returncode": 101})
        self.assertEqual(self.start_count(), 1)

        second_env = dict(self.env, JOURNAL_MODE="match", CARGO_TARGET_DIR=str(self.parent / "target-two"))
        retry = self.invoke_helper(
            second,
            ["test", "--package=domain:0.1.0", "--lib", "--test", "focused", "different-filter", "--", "another-filter"],
            env=second_env,
        )
        self.assertTrue(retry.get("blocked"), retry)
        self.assertIn("oom_confirmed", retry["reason"])
        self.assertEqual(self.start_count(), 1)
        default_retry = self.invoke_helper(
            second,
            ["test", "-p", "domain@0.1.0", "different-default-filter"],
            env=second_env,
        )
        self.assertTrue(default_retry.get("blocked"), default_retry)
        self.assertIn("oom_confirmed", default_retry["reason"])
        self.assertEqual(self.start_count(), 1)

        state_bytes = (self.runtime / "lagrange-dev-check-heavy-state.json").read_bytes()
        for sentinel in (
            b"private-argv-sentinel",
            b"private-env-sentinel",
            b"private-stdout-sentinel",
            b"private-stderr-sentinel",
            b"private-journal-sentinel",
            str(self.parent).encode(),
        ):
            self.assertNotIn(sentinel, state_bytes)
        state = self.state()
        self.assertEqual(state["boot_id"], self.boot_id)
        entry = next(iter(state["entries"].values()))
        self.assertEqual(entry["reason"], "oom_confirmed")
        self.assertTrue(entry["oom_evidence"])
        self.assertGreaterEqual(
            entry["oom_evidence"][0]["received_monotonic"],
            entry["oom_evidence"][0]["occurred_monotonic"],
        )
        self.assertTrue(all("start_ticks" in row for row in entry["processes"]))

        smaller = self.invoke_helper(second, ["test", "-p", "domain", "--test", "focused"], env=dict(self.env, FAKE_CARGO_MODE="success"))
        self.assertEqual(smaller, {"returncode": 0})
        self.assertEqual(self.start_count(), 2)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux procfs and advisory lock")
    def test_sigkill_with_unrelated_oom_event_is_uncertain_not_confirmed(self) -> None:
        result = self.run_local(["test", "-p", "domain", "--lib"], mode="self-kill", journal="unrelated")
        self.assertEqual(result.returncode, -signal.SIGKILL)
        self.assertEqual(self.start_count(), 1)
        self.assertEqual(self.state()["entries"][next(iter(self.state()["entries"]))]["reason"], "abnormal_termination_no_matching_oom")
        with mock.patch.object(dev_check, "_current_boot_id", return_value=self.boot_id, create=True):
            with self.assertRaisesRegex(dev_check.InputError, "abnormal_termination_no_matching_oom"):
                dev_check.run_child_with_heavy_slot(
                    ["cargo", "test", "-p", "domain", "--lib"], cwd=self.repo, env=self.env, lock_directory=self.runtime
                )
        self.assertEqual(self.start_count(), 1)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux procfs and advisory lock")
    def test_journal_unavailable_blocks_with_distinct_reason(self) -> None:
        result = self.run_local(["test", "-p", "domain", "--lib"], mode="self-kill", journal="unavailable")
        self.assertEqual(result.returncode, -signal.SIGKILL)
        entry = next(iter(self.state()["entries"].values()))
        self.assertEqual(entry["reason"], "oom_evidence_unavailable")
        self.assertEqual(self.start_count(), 1)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux procfs and advisory lock")
    def test_correlated_descendant_oom_blocks_even_when_cargo_only_returns_101(self) -> None:
        result = self.run_local(
            ["test", "-p", "domain", "--lib"], mode="compiler-oom-quiet", journal="match"
        )
        self.assertEqual(result.returncode, 101)
        entry = next(iter(self.state()["entries"].values()))
        self.assertEqual(entry["reason"], "oom_confirmed")
        self.assertTrue(entry["oom_evidence"])
        self.assertEqual(self.start_count(), 1)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux procfs and advisory lock")
    def test_matching_victim_without_source_time_suspends_retry(self) -> None:
        result = self.run_local(
            ["test", "-p", "domain", "--lib"], mode="compiler-oom-quiet", journal="missing-source-time"
        )
        self.assertEqual(result.returncode, 101)
        entry = next(iter(self.state()["entries"].values()))
        self.assertEqual(entry["reason"], "oom_event_time_unavailable")
        self.assertEqual(self.start_count(), 1)
        with mock.patch.object(dev_check, "_current_boot_id", return_value=self.boot_id, create=True):
            with self.assertRaisesRegex(dev_check.InputError, "oom_event_time_unavailable"):
                dev_check.run_child_with_heavy_slot(
                    ["cargo", "test", "-p", "domain", "--lib"],
                    cwd=self.repo,
                    env=self.env,
                    lock_directory=self.runtime,
                )
        self.assertEqual(self.start_count(), 1)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux procfs and advisory lock")
    def test_signal_style_137_is_uncertain_without_matching_kernel_evidence(self) -> None:
        result = self.run_local(["test", "-p", "domain", "--lib"], mode="exit137", journal="empty")
        self.assertEqual(result.returncode, 137)
        entry = next(iter(self.state()["entries"].values()))
        self.assertEqual(entry["reason"], "abnormal_termination_no_matching_oom")
        self.assertEqual(entry["oom_evidence"], [])
        self.assertEqual(self.start_count(), 1)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux procfs and advisory lock")
    def test_normal_sigkill_without_oom_is_uncertain_not_confirmed(self) -> None:
        result = self.run_local(["test", "-p", "domain", "--lib"], mode="self-kill", journal="empty")
        self.assertEqual(result.returncode, -signal.SIGKILL)
        entry = next(iter(self.state()["entries"].values()))
        self.assertEqual(entry["reason"], "abnormal_termination_no_matching_oom")
        self.assertEqual(entry["oom_evidence"], [])
        with mock.patch.object(dev_check, "_current_boot_id", return_value=self.boot_id, create=True):
            with self.assertRaisesRegex(dev_check.InputError, "abnormal_termination_no_matching_oom"):
                dev_check.run_child_with_heavy_slot(
                    ["cargo", "test", "-p", "domain", "--lib"],
                    cwd=self.repo,
                    env=dict(self.env, FAKE_CARGO_MODE="success"),
                    lock_directory=self.runtime,
                )
        self.assertEqual(self.start_count(), 1)

    def test_interrupted_helper_with_ordinary_exit_keeps_an_uncertain_block(self) -> None:
        child = mock.Mock(returncode=1)
        child.communicate.side_effect = [KeyboardInterrupt(), ("", "ordinary failure")]
        with mock.patch.object(dev_check, "_current_boot_id", return_value=self.boot_id, create=True):
            with self.install_test_journal("empty"):
                with mock.patch.object(dev_check, "_repository_common_id", return_value="a" * 64):
                    with mock.patch.object(dev_check.subprocess, "Popen", return_value=child):
                        with self.assertRaises(KeyboardInterrupt):
                            dev_check.run_child_with_heavy_slot(
                                ["cargo", "test", "-p", "domain", "--lib"],
                                cwd=self.repo,
                                env=self.env,
                                lock_directory=self.runtime,
                            )
        entry = next(iter(self.state()["entries"].values()))
        self.assertEqual(entry["reason"], "process_tree_observation_incomplete")
        self.assertEqual(self.start_count(), 0)

    def test_kernel_parser_requires_an_oom_victim_message_and_normalizes_boot_id(self) -> None:
        raw_boot = self.boot_id.replace("-", "")
        base = {
            "_BOOT_ID": raw_boot,
            "__REALTIME_TIMESTAMP": str(int(time.time() * 1_000_000)),
            "__MONOTONIC_TIMESTAMP": str(int(time.monotonic() * 1_000_000)),
        }
        generic = dict(base, MESSAGE="[12.5] Killed process 42 (rustc)")
        self.assertEqual(
            dev_check.parse_kernel_oom_events(json.dumps(generic).encode(), self.boot_id), []
        )
        oom = dict(base, MESSAGE="[12.5] Out of memory: Killed process 42 (rustc)")
        events = dev_check.parse_kernel_oom_events(json.dumps(oom).encode(), self.boot_id)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].boot_id, self.boot_id)
        self.assertEqual(events[0].victim_pid, 42)
        self.assertEqual(events[0].source_monotonic, 12.5)

        source_time_only = dict(base, _SOURCE_MONOTONIC_TIMESTAMP="12500000", MESSAGE="Out of memory: Killed process 42 (rustc)")
        events = dev_check.parse_kernel_oom_events(json.dumps(source_time_only).encode(), self.boot_id)
        self.assertEqual(events[0].source_monotonic, 12.5)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux procfs and advisory lock")
    def test_delayed_oom_report_upgrades_the_existing_block_without_spawning(self) -> None:
        result = self.run_local(["test", "-p", "domain", "--lib"], mode="self-kill", journal="delayed")
        self.assertEqual(result.returncode, -signal.SIGKILL)
        key = next(iter(self.state()["entries"]))
        self.assertEqual(self.state()["entries"][key]["reason"], "abnormal_termination_no_matching_oom")
        with mock.patch.object(dev_check, "_current_boot_id", return_value=self.boot_id, create=True), self.install_test_journal("delayed"):
            with self.assertRaisesRegex(dev_check.InputError, "oom_confirmed"):
                dev_check.run_child_with_heavy_slot(
                    ["cargo", "test", "-p", "domain", "--lib"], cwd=self.repo, env=self.env, lock_directory=self.runtime
                )
        self.assertEqual(self.state()["entries"][key]["reason"], "oom_confirmed")
        self.assertEqual(self.start_count(), 1)

    def test_quiet_cargo_failure_rechecks_late_descendant_report_before_retry(self) -> None:
        args = ["test", "-p", "domain", "--lib"]
        self.assertEqual(self.run_local(args, mode="compiler-oom-quiet").returncode, 101)
        with self.assertRaisesRegex(dev_check.InputError, "awaiting_descendant_oom_report"):
            self.run_local(args, mode="success")
        with self.assertRaisesRegex(dev_check.InputError, "oom_confirmed"):
            self.run_local(args, mode="success", journal="match")
        self.assertEqual(self.start_count(), 1)

    def test_compiler_type_error_with_descendant_remains_retryable(self) -> None:
        args = ["test", "-p", "domain", "--lib"]
        self.assertEqual(self.run_local(args, mode="compiler-error", journal="unavailable").returncode, 101)
        self.assertEqual(self.run_local(args, mode="success").returncode, 0)
        self.assertEqual(self.start_count(), 2)

    def test_quiet_cargo_failure_allows_retry_after_complete_empty_journal_window(self) -> None:
        args = ["test", "-p", "domain", "--lib"]
        self.assertEqual(self.run_local(args, mode="compiler-oom-quiet").returncode, 101)
        with mock.patch.object(dev_check, "HEAVY_JOURNAL_LATE_SECONDS", 0):
            self.assertEqual(self.run_local(args, mode="success").returncode, 0)
        self.assertEqual(self.start_count(), 2)

    def test_same_pid_event_after_build_completion_is_not_correlated(self) -> None:
        result = self.run_local(["test", "-p", "domain", "--lib"], mode="self-kill", journal="after-completion")
        self.assertEqual(result.returncode, -signal.SIGKILL)
        entry = next(iter(self.state()["entries"].values()))
        self.assertEqual(entry["reason"], "abnormal_termination_no_matching_oom")
        self.assertEqual(entry["oom_evidence"], [])

    def test_ordinary_compile_failure_preserves_exit_and_allows_retry(self) -> None:
        first = self.run_local(["test", "-p", "domain", "--lib"], mode="ordinary")
        self.assertEqual(first.returncode, 1)
        self.assertIn("ordinary compile failure", first.stderr)
        self.assertEqual(self.state()["entries"], {})
        second = self.run_local(["test", "-p", "domain", "--lib"], mode="success")
        self.assertEqual(second.returncode, 0)
        self.assertEqual(self.start_count(), 2)

    def test_stale_boot_record_does_not_block_current_boot(self) -> None:
        killed = self.run_local(["test", "-p", "domain", "--lib"], mode="self-kill")
        self.assertEqual(killed.returncode, -signal.SIGKILL)
        with mock.patch.object(dev_check, "_current_boot_id", return_value="22222222-2222-4222-8222-222222222222", create=True):
            result = dev_check.run_child_with_heavy_slot(
                ["cargo", "test", "-p", "domain", "--lib"],
                cwd=self.repo,
                env=dict(self.env, FAKE_CARGO_MODE="success"),
                lock_directory=self.runtime,
            )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.state()["boot_id"], "22222222-2222-4222-8222-222222222222")
        self.assertEqual(self.state()["entries"], {})
        self.assertEqual(self.start_count(), 2)

    def test_corrupt_or_incomplete_state_fails_closed_before_child_start(self) -> None:
        state_path = self.runtime / "lagrange-dev-check-heavy-state.json"
        for payload in (b"{bad-json", b'{"schema_version":1,"boot_id":"fixture-boot-id"}'):
            with self.subTest(payload=payload):
                state_path.write_bytes(payload)
                state_path.chmod(0o600)
                with mock.patch.object(dev_check, "_current_boot_id", return_value=self.boot_id, create=True):
                    with self.assertRaisesRegex(dev_check.InputError, "state"):
                        dev_check.run_child_with_heavy_slot(
                            ["cargo", "test", "-p", "domain", "--lib"], cwd=self.repo, env=self.env, lock_directory=self.runtime
                        )
                self.assertEqual(self.start_count(), 0)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Linux advisory lock")
    def test_concurrent_equivalent_attempt_cannot_spawn_while_first_holds_slot(self) -> None:
        errors: list[BaseException] = []
        results: list[subprocess.CompletedProcess[str]] = []
        env = dict(self.env, FAKE_CARGO_MODE="wait", WAIT_FOR_RELEASE="1")

        def first_call() -> None:
            try:
                with mock.patch.object(dev_check, "_current_boot_id", return_value=self.boot_id, create=True):
                    with self.install_test_journal("empty"):
                        results.append(
                            dev_check.run_child_with_heavy_slot(
                                ["cargo", "test", "-p", "domain", "--lib"],
                                cwd=self.repo,
                                env=env,
                                lock_directory=self.runtime,
                            )
                        )
            except BaseException as exc:
                errors.append(exc)

        thread = threading.Thread(target=first_call)
        thread.start()
        try:
            deadline = time.monotonic() + 4
            while not self.ready.exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            self.assertTrue(self.ready.exists(), errors)
            with mock.patch.object(dev_check, "_current_boot_id", return_value=self.boot_id, create=True):
                with self.assertRaises(dev_check.HeavySlotBusy):
                    dev_check.run_child_with_heavy_slot(
                        ["cargo", "test", "--package=domain", "--lib"],
                        cwd=self.repo,
                        env=dict(self.env, FAKE_CARGO_MODE="success"),
                        lock_directory=self.runtime,
                    )
            self.assertEqual(self.start_count(), 1)
        finally:
            self.release.touch()
            thread.join(timeout=6)
        self.assertFalse(thread.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(results[0].returncode, 0)
        self.assertEqual(self.start_count(), 1)

    def test_same_boot_clear_removes_one_block_and_refuses_an_active_holder(self) -> None:
        first = self.run_local(["test", "-p", "domain", "--lib"], mode="self-kill")
        second = self.run_local(["test", "-p", "domain", "--test", "focused"], mode="self-kill")
        self.assertLess(first.returncode, 0)
        self.assertLess(second.returncode, 0)
        state = self.state()
        keys = list(state["entries"])
        self.assertEqual(len(keys), 2)
        with mock.patch.object(dev_check, "_current_boot_id", return_value=self.boot_id, create=True):
            with dev_check.HeavySlot(self.runtime):
                with self.assertRaises(dev_check.HeavySlotBusy):
                    dev_check.clear_heavy_retry_block(
                        scope_id=keys[0], expected_boot_id=self.boot_id, lock_directory=self.runtime
                    )
            with self.assertRaisesRegex(dev_check.InputError, "boot"):
                dev_check.clear_heavy_retry_block(
                    scope_id=keys[0], expected_boot_id="old-boot", lock_directory=self.runtime
                )
            self.assertEqual(set(self.state()["entries"]), set(keys))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    dev_check.main(
                        [
                            "heavy-clear",
                            "--scope-id",
                            keys[0],
                            "--boot-id",
                            self.boot_id,
                            "--heavy-lock-dir",
                            str(self.runtime),
                        ]
                    ),
                    0,
                )
        self.assertEqual(set(self.state()["entries"]), {keys[1]})
        self.assertEqual(stat_mode(self.runtime / "lagrange-dev-check-heavy-state.json")[1], 0o600)


class GitDiscoveryTests(unittest.TestCase):
    def test_base_index_worktree_untracked_deletion_rename_and_secret_filtering(self) -> None:
        repo = TemporaryRepository()
        try:
            (repo.root / ".gitignore").write_text("*.ignored\n", encoding="utf-8")
            (repo.root / "rename-old.py").write_text("def stable_name():\n    return 'stable'\n", encoding="utf-8")
            (repo.root / "deleted.py").write_text("value = 'removed'\n", encoding="utf-8")
            (repo.root / "staged.py").write_text("value = 'before'\n", encoding="utf-8")
            (repo.root / "working.py").write_text("value = 'before'\n", encoding="utf-8")
            command(["git", "add", "."], repo.root)
            command(["git", "commit", "-qm", "discovery fixture"], repo.root)
            base = command(["git", "rev-parse", "HEAD"], repo.root)

            command(["git", "mv", "rename-old.py", "rename-new.py"], repo.root)
            command(["git", "rm", "deleted.py"], repo.root)
            command(["git", "commit", "-qm", "rename and delete"], repo.root)
            (repo.root / "staged.py").write_text("value = 'staged-change'\n", encoding="utf-8")
            command(["git", "add", "staged.py"], repo.root)
            (repo.root / "working.py").write_text("value = 'worktree-change'\n", encoding="utf-8")
            (repo.root / "scripts" / "qa" / "untracked.py").write_text("value = 3\n", encoding="utf-8")
            (repo.root / "ignored.ignored").write_text("ignore this content\n", encoding="utf-8")
            (repo.root / ".env.local").write_text("SENSITIVE_SENTINEL_CONTENT\n", encoding="utf-8")

            changes = dev_check.collect_changes(repo.root, base)
            paths = set(changes["changed_paths"])
            self.assertIn("rename-old.py", paths)
            self.assertIn("rename-new.py", paths)
            self.assertIn("deleted.py", paths)
            self.assertIn("staged.py", paths)
            self.assertIn("working.py", paths)
            self.assertIn("scripts/qa/untracked.py", paths)
            self.assertNotIn("ignored.ignored", paths)
            self.assertNotIn(".env.local", paths)
            self.assertEqual(changes["sensitive_changes_count"], 1)
            self.assertNotIn("SENSITIVE_SENTINEL_CONTENT", json.dumps(changes))
            self.assertIn("deleted.py", changes["all_paths"])
        finally:
            repo.close()

    def test_unknown_and_common_changes_widen_to_all(self) -> None:
        config = dev_check.load_config(ROOT)
        changes = {"changed_paths": ["outside/new_contract.bin"], "sensitive_changes_count": 0}
        selection = dev_check.select_profiles(config, changes)
        self.assertEqual(selection["profiles"], ["all"])
        self.assertEqual(selection["unclassified_paths"], ["outside/new_contract.bin"])
        self.assertTrue(selection["requires_full_integration"])
        common = dev_check.select_profiles(config, {"changed_paths": ["Cargo.lock"], "sensitive_changes_count": 0})
        self.assertEqual(common["profiles"], ["all"])
        self.assertTrue(common["widened_to_all"])

    def test_whitespace_check_covers_untracked_files(self) -> None:
        repo = TemporaryRepository()
        try:
            untracked = repo.root / "src" / "new.py"
            untracked.write_text("value = 2 \n", encoding="utf-8")
            changes = dev_check.collect_changes(repo.root, "HEAD")
            check = dev_check.load_config(ROOT)["checks"]["git-diff-check"]
            argv = dev_check.expand_argv("git-diff-check", check, changes, repo.root)
            result = subprocess.run(
                argv,
                cwd=repo.root,
                text=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("trailing whitespace", result.stdout)
        finally:
            repo.close()


class PreflightBoundaryTests(unittest.TestCase):
    def make_sentinel_repo(self, check: dict, *, tools: dict | None = None) -> TemporaryRepository:
        repo = TemporaryRepository(check, tools=tools)
        return repo

    def run_and_capture(self, repo: TemporaryRepository, *, env: dict[str, str] | None = None) -> tuple[int, dict]:
        with contextlib.redirect_stdout(io.StringIO()):
            status, report = dev_check.run_profile(
                repo.root,
                repo.config,
                "qa",
                "fast",
                environment="local",
                reuse=False,
            )
        return status, report

    def run_docker_preflight(
        self,
        repo: TemporaryRepository,
        bin_dir: Path,
        *,
        probe_failure: BaseException | None = None,
        probe_outcomes: Sequence[BaseException | None] | None = None,
    ) -> tuple[int, dict, str, list[str], int, dict]:
        calls: list[str] = []
        info_calls = 0
        console = io.StringIO()
        real_run = subprocess.run

        def run_with_docker_probe(args: Any, *positional: Any, **kwargs: Any) -> subprocess.CompletedProcess:
            nonlocal info_calls
            argv = args if isinstance(args, (list, tuple)) else []
            if len(argv) >= 2 and argv[0] == "docker" and argv[1] in {"info", "compose"}:
                calls.append(str(argv[1]))
                if argv[1] == "info" and probe_outcomes is not None:
                    outcome = probe_outcomes[info_calls]
                    info_calls += 1
                    if outcome is not None:
                        raise outcome
                elif argv[1] == "info" and probe_failure is not None:
                    raise probe_failure
            return real_run(args, *positional, **kwargs)

        values = {"PATH": str(bin_dir), "DEV_CHECK_DOCKER_CALLS": str(bin_dir.parent / "docker-calls")}
        captured_preflight: list[dict] = []
        original_preflight = dev_check.preflight_profile

        def capture_preflight(*args: Any, **kwargs: Any) -> dict:
            result = original_preflight(*args, **kwargs)
            captured_preflight.append(result)
            return result

        with mock.patch.dict(os.environ, values), mock.patch.object(dev_check, "ROOT", repo.root), \
             mock.patch.object(dev_check, "load_config", return_value=repo.config), \
             mock.patch.object(dev_check, "preflight_profile", side_effect=capture_preflight), \
             mock.patch.object(dev_check.subprocess, "run", side_effect=run_with_docker_probe), \
             contextlib.redirect_stdout(console):
            status = dev_check.main([
                "preflight", "--profile", "qa", "--stage", "integration", "--base", "HEAD", "--environment", "ci"
            ])
            run_status, run_report = dev_check.run_profile(
                repo.root, repo.config, "qa", "fast", environment="ci", reuse=False
            )
        if len(captured_preflight) != 2:
            raise AssertionError("CLI and run path did not produce their preflight reports")
        report = {
            "status": captured_preflight[0]["status"],
            "preflight": captured_preflight[0],
            "checks_not_run": captured_preflight[0]["checks_not_run"],
        }
        return status, report, console.getvalue(), calls, run_status, run_report

    def make_docker_integration_repo(self, *, sentinel: Path) -> TemporaryRepository:
        check = {
            "label": "must not start",
            "argv": [sys.executable, "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('started')", str(sentinel)],
            "cwd": ".",
            "inputs": ["src/**/*.py"],
            "reuse": False,
            "tools": ["docker"],
            "docker_daemon": True,
            "timeout_seconds": 5,
        }
        tools = {
            "git": copy.deepcopy(dev_check.load_config(ROOT)["tools"]["git"]),
            "docker": copy.deepcopy(dev_check.load_config(ROOT)["tools"]["docker"]),
        }
        repo = self.make_sentinel_repo(check, tools=tools)
        repo.config["profiles"]["qa"]["integration"] = ["python-syntax"]
        repo.config["integration_requirements"]["qa"].update({
            "tools": ["docker"], "docker_daemon": True, "docker_compose": True,
        })
        return repo

    def test_missing_tool_blocks_before_sentinel_child(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-sentinel-") as temp:
            sentinel = Path(temp) / "started"
            check = {
                "label": "must not start",
                "argv": [sys.executable, "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('started')", str(sentinel)],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": False,
                "tools": ["absent-command"],
                "timeout_seconds": 5,
            }
            tools = {
                "git": copy.deepcopy(dev_check.load_config(ROOT)["tools"]["git"]),
                "absent-command": {"version_argv": ["dev-check-tool-that-does-not-exist", "--version"], "version_regex": "^TOOL ([0-9.]+)"},
            }
            repo = self.make_sentinel_repo(check, tools=tools)
            try:
                status, report = self.run_and_capture(repo)
                self.assertEqual(status, 2)
                self.assertIn("missing tool: absent-command", report["preflight"]["errors"])
                self.assertFalse(sentinel.exists())
            finally:
                repo.close()

    def test_wrong_tool_version_blocks_before_sentinel_child(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-fake-bin-") as temp:
            bin_dir = Path(temp) / "bin"
            bin_dir.mkdir()
            actual_git = shutil.which("git")
            self.assertIsNotNone(actual_git)
            (bin_dir / "git").symlink_to(actual_git)
            fake = bin_dir / "fake-tool"
            fake.write_text("#!/bin/sh\nprintf 'TOOL 1.0\\n'\n", encoding="utf-8")
            fake.chmod(0o700)
            sentinel = Path(temp) / "started"
            check = {
                "label": "must not start",
                "argv": [sys.executable, "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('started')", str(sentinel)],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": False,
                "tools": ["fake-tool"],
                "timeout_seconds": 5,
            }
            tools = {
                "git": copy.deepcopy(dev_check.load_config(ROOT)["tools"]["git"]),
                "fake-tool": {"version_argv": ["fake-tool", "--version"], "version_regex": "^TOOL ([0-9.]+)", "exact": "2.0"},
            }
            repo = self.make_sentinel_repo(check, tools=tools)
            try:
                with mock.patch.dict(os.environ, {"PATH": str(bin_dir)}):
                    status, report = self.run_and_capture(repo)
                self.assertEqual(status, 2)
                self.assertTrue(any("wrong version for fake-tool" in item for item in report["preflight"]["errors"]))
                self.assertFalse(sentinel.exists())
            finally:
                repo.close()

    def test_cargo_formatter_executes_pinned_toolchain_under_override_and_receipts_it(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-fake-cargo-") as temp:
            temp_root = Path(temp)
            bin_dir = temp_root / "bin"
            bin_dir.mkdir()
            actual_git = shutil.which("git")
            self.assertIsNotNone(actual_git)
            (bin_dir / "git").symlink_to(actual_git)
            capture = temp_root / "cargo-invocation.txt"
            fake_cargo = bin_dir / "cargo"
            fake_cargo.write_text(
                "#!/bin/sh\n"
                "if [ \"$1\" = \"+1.97.1\" ] && [ \"$2\" = \"--version\" ]; then printf 'cargo 1.97.1 (fixture)\\n'; exit 0; fi\n"
                "{ printf 'toolchain=%s\\n' \"$RUSTUP_TOOLCHAIN\"; printf 'auto=%s\\n' \"$RUSTUP_AUTO_INSTALL\"; printf 'formatter=%s\\n' \"${RUSTFMT-unset}\"; printf 'argv=%s\\n' \"$*\"; } > \"$DEV_CHECK_CARGO_CAPTURE\"\n"
                "if [ -n \"${RUSTFMT-}\" ]; then exit 46; fi\n"
                "if [ \"$1\" = \"+1.97.1\" ] && [ \"$2\" = \"fmt\" ]; then exit 0; fi\n"
                "printf 'wrong toolchain selection\\n' >&2; exit 45\n",
                encoding="utf-8",
            )
            fake_cargo.chmod(0o700)
            fake_rustfmt = bin_dir / "rustfmt"
            fake_rustfmt.write_text(
                "#!/bin/sh\nif [ \"$1\" = \"+1.97.1\" ] && [ \"$2\" = \"--version\" ]; then printf 'rustfmt 1.97.1\\n'; exit 0; fi\nexit 45\n",
                encoding="utf-8",
            )
            fake_rustfmt.chmod(0o700)

            check = copy.deepcopy(dev_check.load_config(ROOT)["checks"]["cargo-format"])
            check["pin_manifest"] = False
            check["inputs"] = ["src/**/*.py"]
            repo = TemporaryRepository(check, tools={
                "git": copy.deepcopy(dev_check.load_config(ROOT)["tools"]["git"]),
                "cargo": copy.deepcopy(dev_check.load_config(ROOT)["tools"]["cargo"]),
                "rustfmt": copy.deepcopy(dev_check.load_config(ROOT)["tools"]["rustfmt"]),
            })
            repo.config["checks"]["cargo-format"] = check
            repo.config["profiles"]["rust"]["fast"] = ["cargo-format"]
            repo.write_config()
            try:
                with mock.patch.dict(
                    os.environ,
                    {
                        "PATH": str(bin_dir),
                        "RUSTUP_TOOLCHAIN": "stable-override",
                        "RUSTFMT": "/unverified/formatter",
                        "DEV_CHECK_CARGO_CAPTURE": str(capture),
                    },
                ):
                    status, report = dev_check.run_profile(
                        repo.root,
                        repo.config,
                        "rust",
                        "fast",
                        environment="local",
                        reuse=False,
                    )
                self.assertEqual(status, 0)
                self.assertEqual(report["results"][0]["verdict"], "PASS")
                invocation = capture.read_text(encoding="utf-8")
                self.assertIn("toolchain=stable-override", invocation)
                self.assertIn("auto=0", invocation)
                self.assertIn("formatter=unset", invocation)
                self.assertIn("argv=+1.97.1 fmt --all -- --check", invocation)
                receipt = json.loads((repo.root / report["receipt_dir"] / "cargo-format.json").read_text(encoding="utf-8"))
                self.assertEqual(receipt["argv"][0:3], ["cargo", "+1.97.1", "fmt"])
                self.assertEqual(receipt["tool_facts"]["cargo"]["version"], "1.97.1")
                self.assertTrue(receipt["reuse_eligible"])
                self.assertIn("RUSTUP_TOOLCHAIN", receipt["environment_facts"])
                self.assertEqual(receipt["environment_facts"]["RUSTUP_TOOLCHAIN"]["value"], "stable-override")
                self.assertEqual(receipt["environment_facts"]["RUSTUP_AUTO_INSTALL"]["value"], "0")
                self.assertEqual(receipt["environment_facts"]["RUSTFMT"], {
                    "present": False, "sha256": None, "dispatcher_override": True,
                })
            finally:
                repo.close()

    def test_missing_environment_name_blocks_without_echoing_values_or_starting_child(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-env-") as temp:
            sentinel = Path(temp) / "started"
            check = {
                "label": "must not start",
                "argv": [sys.executable, "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('started')", str(sentinel)],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": False,
                "tools": [],
                "required_env": ["DEV_CHECK_REQUIRED_SENTINEL"],
                "timeout_seconds": 5,
            }
            repo = self.make_sentinel_repo(check)
            try:
                with mock.patch.dict(os.environ, {}, clear=False):
                    os.environ.pop("DEV_CHECK_REQUIRED_SENTINEL", None)
                    status, report = self.run_and_capture(repo)
                self.assertEqual(status, 2)
                self.assertTrue(any("DEV_CHECK_REQUIRED_SENTINEL" in item for item in report["preflight"]["errors"]))
                self.assertNotIn("SENSITIVE", json.dumps(report))
                self.assertFalse(sentinel.exists())
            finally:
                repo.close()

    def test_symlink_and_permission_failures_do_not_repair_or_start_child(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-output-") as temp:
            base = Path(temp)
            outside = base / "outside"
            outside.mkdir(mode=0o700)
            os.chmod(outside, 0o700)
            repo = TemporaryRepository({
                "label": "must not start",
                "argv": [sys.executable, "-c", "raise SystemExit(99)"],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": False,
                "tools": [],
            })
            try:
                receipt_parent = repo.root / "target" / "dev-check"
                receipt_parent.symlink_to(outside, target_is_directory=True)
                before = stat_mode(outside)
                status, report = self.run_and_capture(repo)
                self.assertEqual(status, 2)
                self.assertTrue(any("symlink" in item for item in report["preflight"]["errors"]))
                self.assertEqual(stat_mode(outside), before)
                receipt_parent.unlink()
                receipt_parent.mkdir(mode=0o755)
                os.chmod(receipt_parent, 0o755)
                before = stat_mode(receipt_parent)
                status, report = self.run_and_capture(repo)
                self.assertEqual(status, 2)
                self.assertTrue(any("private" in item for item in report["preflight"]["errors"]))
                self.assertEqual(stat_mode(receipt_parent), before)
            finally:
                repo.close()

    def test_docker_daemon_unavailable_blocks_before_sentinel_child(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-docker-") as temp:
            bin_dir = Path(temp) / "bin"
            bin_dir.mkdir()
            actual_git = shutil.which("git")
            self.assertIsNotNone(actual_git)
            (bin_dir / "git").symlink_to(actual_git)
            fake_docker = bin_dir / "docker"
            fake_docker.write_text(
                "#!/bin/sh\nprintf '%s\\n' \"$*\" >>\"$DEV_CHECK_DOCKER_CALLS\"\n"
                "if [ \"$1\" = info ]; then printf 'DOCKER_DIAGNOSTIC_SECRET_SENTINEL\\n'; printf 'DOCKER_DIAGNOSTIC_SECRET_SENTINEL\\n' >&2; exit 23; fi\n"
                "if [ \"$1\" = compose ]; then printf 'Docker Compose version v2.0.0\\n'; exit 0; fi\n"
                "printf 'Docker version 28.0.0, build test\\n'\n",
                encoding="utf-8",
            )
            fake_docker.chmod(0o700)
            sentinel = Path(temp) / "started"
            repo = self.make_docker_integration_repo(sentinel=sentinel)
            try:
                status, report, console, calls, run_status, run_report = self.run_docker_preflight(repo, bin_dir)
                self.assertEqual(status, 2)
                self.assertEqual(report["status"], "BLOCKED")
                self.assertTrue(report["checks_not_run"])
                self.assertEqual(run_status, 2)
                self.assertEqual(run_report["status"], "BLOCKED")
                self.assertTrue(run_report["checks_not_run"])
                self.assertTrue(any("Docker daemon unavailable" in item for item in report["preflight"]["errors"]))
                observation = next(item for item in report["preflight"]["observations"] if item.get("kind") == "docker-daemon")
                self.assertFalse(observation["available"])
                self.assertEqual(observation["diagnostic"], {"reason": "NONZERO_EXIT", "returncode": 23})
                self.assertEqual(calls, ["info", "info"])
                self.assertEqual(observation["attempts"], 1)
                self.assertEqual(
                    (Path(temp) / "docker-calls").read_text(encoding="utf-8").splitlines(),
                    ["--version", "info --format {{.ServerVersion}}", "--version", "info --format {{.ServerVersion}}"],
                )
                self.assertFalse(sentinel.exists())
                self.assertFalse((repo.root / "target" / "dev-check").exists())
                self.assertNotIn("DOCKER_DIAGNOSTIC_SECRET_SENTINEL", json.dumps(report))
                self.assertNotIn("DOCKER_DIAGNOSTIC_SECRET_SENTINEL", console)
                self.assertIn("Docker daemon: unavailable", console)
                self.assertIn("Docker daemon probe: NONZERO_EXIT (exit 23)", console)
                self.assertNotIn("Docker daemon probe attempts", console)
            finally:
                repo.close()

    def test_docker_daemon_os_error_and_timeout_diagnostics_are_bounded(self) -> None:
        secret = "DOCKER_DIAGNOSTIC_SECRET_SENTINEL"
        for case, failure, expected in (
            ("os-error", OSError(errno.EACCES, secret, secret), {"reason": "OS_ERROR", "errno": "EACCES"}),
            ("timeout", subprocess.TimeoutExpired(["docker", "info", secret], 8, output=secret, stderr=secret),
             {"reason": "TIMEOUT", "timeout_seconds": 8}),
        ):
            with self.subTest(case=case), tempfile.TemporaryDirectory(prefix="dev-check-docker-probe-") as temp:
                bin_dir = Path(temp) / "bin"
                bin_dir.mkdir()
                actual_git = shutil.which("git")
                self.assertIsNotNone(actual_git)
                (bin_dir / "git").symlink_to(actual_git)
                fake_docker = bin_dir / "docker"
                fake_docker.write_text(
                    "#!/bin/sh\n"
                    "if [ \"$1\" = --version ]; then printf 'Docker version 28.0.0, build test\\n'; exit 0; fi\n"
                    "printf 'unexpected docker invocation\\n' >&2; exit 99\n",
                    encoding="utf-8",
                )
                fake_docker.chmod(0o700)
                sentinel = Path(temp) / "started"
                repo = self.make_docker_integration_repo(sentinel=sentinel)
                try:
                    status, report, console, calls, run_status, run_report = self.run_docker_preflight(
                        repo, bin_dir, probe_failure=failure
                    )
                    self.assertEqual(status, 2)
                    self.assertEqual(report["status"], "BLOCKED")
                    self.assertTrue(report["checks_not_run"])
                    self.assertEqual(run_status, 2)
                    self.assertEqual(run_report["status"], "BLOCKED")
                    self.assertTrue(run_report["checks_not_run"])
                    self.assertTrue(any("Docker daemon unavailable (docker info result unavailable)" in item
                                        for item in report["preflight"]["errors"]))
                    observation = next(item for item in report["preflight"]["observations"] if item.get("kind") == "docker-daemon")
                    self.assertFalse(observation["available"])
                    self.assertEqual(observation["diagnostic"], expected)
                    attempts = 2 if case == "timeout" else 1
                    self.assertEqual(calls, ["info"] * (2 * attempts))
                    self.assertEqual(observation["attempts"], attempts)
                    self.assertFalse(sentinel.exists())
                    self.assertFalse((repo.root / "target" / "dev-check").exists())
                    combined = json.dumps(report) + console
                    self.assertNotIn(secret, combined)
                    for field in ("filename", "cmd", "stdout", "stderr"):
                        self.assertNotIn(field, observation["diagnostic"])
                    self.assertIn("Docker daemon: unavailable", console)
                    if case == "timeout":
                        self.assertIn("Docker daemon probe: TIMEOUT (timeout 8s)", console)
                        self.assertIn("Docker daemon probe attempts: 2", console)
                    else:
                        self.assertIn("Docker daemon probe: OS_ERROR (errno EACCES)", console)
                        self.assertNotIn("Docker daemon probe attempts", console)
                finally:
                    repo.close()

    def test_docker_daemon_probe_repeats_once_after_a_timeout_and_then_succeeds(self) -> None:
        timeout = subprocess.TimeoutExpired(["docker", "info"], 8)
        with tempfile.TemporaryDirectory(prefix="dev-check-docker-retry-") as temp:
            bin_dir = Path(temp) / "bin"
            bin_dir.mkdir()
            actual_git = shutil.which("git")
            self.assertIsNotNone(actual_git)
            (bin_dir / "git").symlink_to(actual_git)
            fake_docker = bin_dir / "docker"
            fake_docker.write_text(
                "#!/bin/sh\n"
                "if [ \"$1\" = info ]; then printf '28.0.0\\n'; exit 0; fi\n"
                "if [ \"$1\" = compose ]; then printf 'Docker Compose version v2.0.0\\n'; exit 0; fi\n"
                "printf 'Docker version 28.0.0, build test\\n'\n",
                encoding="utf-8",
            )
            fake_docker.chmod(0o700)
            sentinel = Path(temp) / "started"
            repo = self.make_docker_integration_repo(sentinel=sentinel)
            try:
                status, report, console, calls, run_status, run_report = self.run_docker_preflight(
                    repo, bin_dir, probe_outcomes=[timeout, None, timeout, None]
                )
                observation = next(item for item in report["preflight"]["observations"] if item.get("kind") == "docker-daemon")
                self.assertTrue(observation["available"])
                self.assertEqual(observation["diagnostic"], {"reason": "SUCCESS", "returncode": 0})
                self.assertEqual(observation["attempts"], 2)
                # Two commands ran, and each repeated its timed-out probe exactly once.
                self.assertEqual([call for call in calls if call == "info"], ["info"] * 4)
                self.assertFalse(any("Docker daemon unavailable" in item for item in report["preflight"]["errors"]))
                self.assertNotEqual(run_report["status"], "BLOCKED")
                self.assertIn("Docker daemon: available", console)
                self.assertIn("Docker daemon probe attempts: 2", console)
                self.assertNotIn("Docker daemon unavailable", console)
            finally:
                repo.close()

    def test_docker_probe_attempts_line_is_rendered_only_for_bounded_retry_counts(self) -> None:
        def render(attempts: Any) -> str:
            return dev_check.render_preflight({
                "status": "PASS", "profile": "qa", "stage": "integration", "environment": "ci",
                "observations": [{"kind": "docker-daemon", "available": True, "attempts": attempts,
                                  "diagnostic": {"reason": "SUCCESS", "returncode": 0}}],
                "errors": [],
            })

        self.assertIn("  Docker daemon probe attempts: 2", render(2))
        for value in (1, True, 3, "2", None):
            with self.subTest(attempts=value):
                self.assertNotIn("Docker daemon probe attempts", render(value))

    def test_docker_probe_diagnostic_classification_is_closed(self) -> None:
        self.assertEqual(
            dev_check.docker_probe_diagnostic(subprocess.CompletedProcess(["docker"], 0, "  28.0  \n", "")),
            {"reason": "SUCCESS", "returncode": 0},
        )
        self.assertEqual(
            dev_check.docker_probe_diagnostic(subprocess.CompletedProcess(["docker"], 0, " \n", "")),
            {"reason": "EMPTY_OUTPUT", "returncode": 0},
        )
        self.assertEqual(
            dev_check.docker_probe_diagnostic(subprocess.CompletedProcess(["docker"], 0, b"bytes", b"")),
            {"reason": "UNKNOWN", "returncode": 0},
        )
        self.assertEqual(
            dev_check.safe_docker_errno(999999),
            "UNKNOWN",
        )
        self.assertEqual(
            dev_check.docker_probe_diagnostic(None, OSError("DOCKER_DIAGNOSTIC_SECRET_SENTINEL")),
            {"reason": "OS_ERROR", "errno": "UNKNOWN"},
        )
        rendered = dev_check.render_preflight({
            "status": "BLOCKED", "profile": "qa", "stage": "integration", "environment": "ci",
            "observations": [{"kind": "docker-daemon", "available": False,
                              "diagnostic": {"reason": ["DOCKER_DIAGNOSTIC_SECRET_SENTINEL"],
                                             "errno": "DOCKER_DIAGNOSTIC_SECRET_SENTINEL"}}],
            "errors": [],
        })
        self.assertIn("Docker daemon probe: UNKNOWN", rendered)
        self.assertNotIn("DOCKER_DIAGNOSTIC_SECRET_SENTINEL", rendered)

    def test_eaddrinuse_is_distinct_and_foreign_listener_is_preserved(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-port-") as temp:
            sentinel = Path(temp) / "started"
            check = {
                "label": "must not start",
                "argv": [sys.executable, "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('started')", str(sentinel)],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": False,
                "tools": [],
                "ports": [{"name": "DEV_CHECK_TEST_PORT", "default": 1}],
                "timeout_seconds": 5,
            }
            repo = self.make_sentinel_repo(check)
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                listener.bind(("127.0.0.1", 0))
                listener.listen(1)
                port = listener.getsockname()[1]
                with mock.patch.dict(os.environ, {"DEV_CHECK_TEST_PORT": str(port)}):
                    status, report = self.run_and_capture(repo)
                self.assertEqual(status, 2)
                self.assertTrue(any(f"port {port} unavailable: observed errno EADDRINUSE" in item for item in report["preflight"]["errors"]))
                self.assertFalse(sentinel.exists())
                self.assertEqual(listener.getsockname()[1], port)
            finally:
                listener.close()
                repo.close()

    def test_eacces_and_eperm_are_reported_without_calling_them_busy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-denied-port-") as temp:
            sentinel = Path(temp) / "started"
            check = {
                "label": "must not start",
                "argv": [sys.executable, "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('started')", str(sentinel)],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": False,
                "tools": [],
                "ports": [{"name": "DEV_CHECK_TEST_PORT", "default": 12345}],
                "timeout_seconds": 5,
            }
            repo = self.make_sentinel_repo(check)
            try:
                for number, name in ((errno.EACCES, "EACCES"), (errno.EPERM, "EPERM")):
                    with mock.patch.object(dev_check.socket, "socket", side_effect=OSError(number, "denied")):
                        status, report = self.run_and_capture(repo)
                    self.assertEqual(status, 2)
                    self.assertTrue(any(f"observed errno {name}" in item for item in report["preflight"]["errors"]))
                    self.assertFalse(any("unavailable: observed errno EADDRINUSE" in item for item in report["preflight"]["errors"]))
                    self.assertFalse(sentinel.exists())
            finally:
                repo.close()

    def test_explicit_api_web_port_collision_blocks_before_child_and_same_name_deduplicates(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-port-collision-") as temp:
            sentinel = Path(temp) / "started"
            check = {
                "label": "must not start on colliding endpoints",
                "argv": [sys.executable, "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('started')", str(sentinel)],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": False,
                "tools": [],
                "ports": [
                    {"name": "CANDIDATE_E2E_API_PORT", "default": 38182},
                    {"name": "CANDIDATE_E2E_WEB_PORT", "default": 33001},
                ],
                "timeout_seconds": 5,
            }
            repo = self.make_sentinel_repo(check)
            try:
                with mock.patch.dict(
                    os.environ,
                    {"CANDIDATE_E2E_API_PORT": "38182", "CANDIDATE_E2E_WEB_PORT": "38182"},
                ):
                    status, report = self.run_and_capture(repo)
                self.assertEqual(status, 2)
                self.assertIn(
                    "configured endpoint port collision: CANDIDATE_E2E_API_PORT and CANDIDATE_E2E_WEB_PORT both use 38182",
                    report["preflight"]["errors"],
                )
                self.assertFalse(sentinel.exists())
                duplicate = dev_check.normalize_ports([
                    {"name": "CANDIDATE_E2E_API_PORT", "default": 38182},
                    {"name": "CANDIDATE_E2E_API_PORT", "default": 38182},
                ])
                self.assertEqual(len(duplicate), 1)
                self.assertFalse(duplicate[0].get("collision"))
                qa_requirements = dev_check.requirement_context(
                    dev_check.load_config(ROOT),
                    "qa",
                    "fast",
                    dev_check.selected_ids(dev_check.load_config(ROOT), "qa", "fast"),
                )
                self.assertFalse(qa_requirements["docker_daemon"])
                self.assertFalse(qa_requirements["ports"])
            finally:
                repo.close()


class StaticFileEvidenceTests(unittest.TestCase):
    def make_repo(self) -> TemporaryRepository:
        return TemporaryRepository()

    def capture(self, repo: TemporaryRepository, paths: list[str] | None = None) -> tuple[dict[str, Any], Path]:
        summary = dev_check.capture_static_files(repo.root, paths or ["src/input.py"])
        return summary, repo.root / summary["index_path"]

    def cli(self, repo: TemporaryRepository, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(repo.root / "scripts" / "qa" / "dev-check.py"), "evidence", *args],
            cwd=cwd or repo.root,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

    def test_cli_capture_verify_from_subdirectory_write_private_concise_results(self) -> None:
        repo = self.make_repo()
        try:
            child = repo.root / "apps" / "web"
            child.mkdir(parents=True)
            (repo.root / "src" / "input.py").write_text("STATIC_SOURCE_SENTINEL\n", encoding="utf-8")
            captured = self.cli(repo, "--path", "src/input.py", "--path", "src/input.py", "--format", "json", cwd=child)
            self.assertEqual(captured.returncode, 0, captured.stderr)
            capture_summary = json.loads(captured.stdout)
            self.assertEqual(capture_summary["status"], "STATIC_FILES_CAPTURED")
            self.assertEqual(capture_summary["unique_files"], 1)
            self.assertEqual(capture_summary["total_bytes_read"], len(b"STATIC_SOURCE_SENTINEL\n"))
            self.assertNotIn("STATIC_SOURCE_SENTINEL", captured.stdout)
            index_path = repo.root / capture_summary["index_path"]
            self.assertEqual(stat_mode(index_path)[1], 0o600)
            receipt = repo.root / capture_summary["receipt_path"]
            self.assertEqual(stat_mode(receipt)[1], 0o700)
            index = json.loads(index_path.read_text(encoding="utf-8"))
            self.assertEqual(set(index), {"schema_version", "files"})
            self.assertEqual(index["files"][0]["path"], "src/input.py")

            verified = self.cli(repo, "--index", capture_summary["index_path"], "--format", "json", cwd=child)
            self.assertEqual(verified.returncode, 0, verified.stderr)
            result_summary = json.loads(verified.stdout)
            self.assertEqual(result_summary["status"], "STATIC_FILES_MATCH")
            self.assertEqual(result_summary["unique_files"], 1)
            self.assertEqual(result_summary["total_bytes_read"], len(b"STATIC_SOURCE_SENTINEL\n"))
            result_path = repo.root / result_summary["result_path"]
            self.assertEqual(stat_mode(result_path)[1], 0o600)
            self.assertEqual(json.loads(result_path.read_text(encoding="utf-8")), result_summary)

            text_capture = self.cli(repo, "--path", "docs/note.md")
            self.assertEqual(text_capture.returncode, 0, text_capture.stderr)
            self.assertIn("STATIC_FILES_CAPTURED", text_capture.stdout)
            self.assertIn("Index: target/dev-check/", text_capture.stdout)
            text_verify = self.cli(repo, "--index", capture_summary["index_path"])
            self.assertEqual(text_verify.returncode, 0, text_verify.stderr)
            self.assertIn("STATIC_FILES_MATCH", text_verify.stdout)
            self.assertIn("Result: target/dev-check/", text_verify.stdout)
        finally:
            repo.close()

    def test_cli_mismatch_and_invalid_input_exit_codes(self) -> None:
        repo = self.make_repo()
        try:
            captured, index_path = self.capture(repo)
            (repo.root / "src" / "input.py").write_text("changed\n", encoding="utf-8")
            mismatch = self.cli(repo, "--index", index_path.relative_to(repo.root).as_posix(), "--format", "json")
            self.assertEqual(mismatch.returncode, 1, mismatch.stderr)
            self.assertEqual(json.loads(mismatch.stdout)["status"], "STATIC_FILES_MISMATCH")
            self.assertIn("sha256", json.loads(mismatch.stdout)["failures"][0]["fields"])
            invalid = self.cli(repo, "--path", "secrets/hidden.json", "--format", "json")
            self.assertEqual(invalid.returncode, 2)
            self.assertIn("ERROR:", invalid.stderr)
            self.assertNotIn("STATIC_FILES_CAPTURED", invalid.stdout)
            missing_mode = self.cli(repo, "--format", "json")
            self.assertEqual(missing_mode.returncode, 2)
            self.assertEqual(captured["unique_files"], 1)
        finally:
            repo.close()

    def test_duplicate_capture_and_identical_index_rows_open_each_source_once(self) -> None:
        repo = self.make_repo()
        try:
            opened: list[str] = []
            real_open = dev_check.open_repo_file

            def counted(root: Path, relative: str):
                opened.append(relative)
                return real_open(root, relative)

            with mock.patch.object(dev_check, "open_repo_file", side_effect=counted):
                summary = dev_check.capture_static_files(repo.root, ["src/input.py", "src/input.py"])
            self.assertEqual(summary["unique_files"], 1)
            self.assertEqual(opened, ["src/input.py"])

            index_path = repo.root / summary["index_path"]
            index = json.loads(index_path.read_text(encoding="utf-8"))
            index["files"].append(copy.deepcopy(index["files"][0]))
            index_path.write_text(json.dumps(index), encoding="utf-8")
            opened.clear()
            with mock.patch.object(dev_check, "open_repo_file", side_effect=counted):
                result, status = dev_check.verify_static_files(repo.root, summary["index_path"])
            self.assertEqual(status, 0)
            self.assertEqual(result["unique_files"], 1)
            self.assertEqual(opened.count("src/input.py"), 1)
        finally:
            repo.close()

    def test_conflicting_duplicate_and_late_invalid_row_open_zero_sources(self) -> None:
        repo = self.make_repo()
        try:
            summary, _ = self.capture(repo)
            original = dev_check.read_static_file(repo.root, "src/input.py")
            cases = []
            conflict = copy.deepcopy(original)
            conflict["sha256"] = "0" * 64
            cases.append([original, conflict])
            invalid_late = copy.deepcopy(original)
            invalid_late["mode"] = 664
            cases.append([original, invalid_late])
            real_open = dev_check.open_repo_file
            for rows in cases:
                index_path = repo.root / "docs" / "test-index.json"
                index_path.write_text(json.dumps({"schema_version": 1, "files": rows}), encoding="utf-8")
                opened: list[str] = []

                def counted(root: Path, relative: str):
                    opened.append(relative)
                    return real_open(root, relative)

                with mock.patch.object(dev_check, "open_repo_file", side_effect=counted):
                    with self.assertRaises(dev_check.InputError):
                        dev_check.verify_static_files(repo.root, "docs/test-index.json")
                self.assertNotIn("src/input.py", opened)
                self.assertEqual(opened, ["docs/test-index.json"])
            self.assertEqual(summary["unique_files"], 1)
        finally:
            repo.close()

    def test_changed_bytes_mode_mtime_and_missing_sources_are_mismatches(self) -> None:
        for mutation, expected_field in (("bytes", "sha256"), ("mode", "mode"), ("mtime", "mtime_ns"), ("missing", "missing")):
            with self.subTest(mutation=mutation):
                repo = self.make_repo()
                try:
                    summary, _ = self.capture(repo)
                    path = repo.root / "src" / "input.py"
                    if mutation == "bytes":
                        path.write_text("different content\n", encoding="utf-8")
                    elif mutation == "mode":
                        path.chmod(0o600)
                    elif mutation == "mtime":
                        info = path.stat()
                        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + 5_000_000))
                    else:
                        path.unlink()
                    result, status = dev_check.verify_static_files(repo.root, summary["index_path"])
                    self.assertEqual(status, 1)
                    self.assertIn(expected_field, result["failures"][0]["fields"])
                finally:
                    repo.close()

    def test_stream_mutation_and_replacement_are_refused(self) -> None:
        for action in ("mutate", "replace", "unlink"):
            with self.subTest(action=action):
                repo = self.make_repo()
                try:
                    source = repo.root / "src" / "input.py"
                    source.write_bytes(b"a" * (1024 * 1024 + 20))
                    real_open = dev_check.open_repo_file
                    opened: list[str] = []

                    class MutatingReader:
                        def __init__(self, stream):
                            self.stream = stream
                            self.changed = False

                        def __enter__(self):
                            return self

                        def __exit__(self, *_args):
                            self.stream.close()

                        def fileno(self):
                            return self.stream.fileno()

                        def read(self, size: int = -1):
                            data = self.stream.read(size)
                            if not self.changed:
                                self.changed = True
                                if action == "mutate":
                                    source.write_bytes(b"b" * (1024 * 1024 + 20))
                                elif action == "replace":
                                    replacement = source.with_suffix(".replacement")
                                    replacement.write_bytes(b"b" * (1024 * 1024 + 20))
                                    os.replace(replacement, source)
                                else:
                                    source.unlink()
                            return data

                    def mutating_open(root: Path, relative: str):
                        opened.append(relative)
                        return MutatingReader(real_open(root, relative))

                    with mock.patch.object(dev_check, "open_repo_file", side_effect=mutating_open):
                        with self.assertRaises(dev_check.StaticReadFailure) as error:
                            dev_check.read_static_file(repo.root, "src/input.py")
                    self.assertEqual(error.exception.field, "changed_during_read")
                    self.assertEqual(error.exception.bytes_read, 1024 * 1024 + 20)
                    self.assertEqual(opened, ["src/input.py"])
                finally:
                    repo.close()

    def test_each_verification_reopens_and_rehashes_sources(self) -> None:
        repo = self.make_repo()
        try:
            summary, _ = self.capture(repo)
            opened: list[str] = []
            real_open = dev_check.open_repo_file

            def counted(root: Path, relative: str):
                opened.append(relative)
                return real_open(root, relative)

            with mock.patch.object(dev_check, "open_repo_file", side_effect=counted):
                first, first_status = dev_check.verify_static_files(repo.root, summary["index_path"])
                second, second_status = dev_check.verify_static_files(repo.root, summary["index_path"])
            self.assertEqual((first_status, second_status), (0, 0))
            self.assertEqual(opened.count("src/input.py"), 2)
            self.assertEqual(first["total_bytes_read"], second["total_bytes_read"])
        finally:
            repo.close()

    def test_malformed_bounds_and_unsafe_paths_are_rejected_before_source_open(self) -> None:
        repo = self.make_repo()
        try:
            row = dev_check.read_static_file(repo.root, "src/input.py")
            index_path = repo.root / "docs" / "test-index.json"
            bad_indexes = [
                {"schema_version": True, "files": [row]},
                {"schema_version": 1, "files": [row], "extra": True},
                {"schema_version": 1, "files": [dict(row, size=True)]},
                {"schema_version": 1, "files": [dict(row, sha256="A" * 64)]},
                {"schema_version": 1, "files": [{key: value for key, value in row.items() if key != "lf"}]},
                {"schema_version": 1, "files": [dict(row, path="src/../src/input.py")]},
                {"schema_version": 1, "files": [dict(row, path=".git/config")]},
                {"schema_version": 1, "files": []},
                {"schema_version": 1, "files": [row] * (dev_check.STATIC_INDEX_MAX_ROWS + 1)},
            ]
            for bad_index in bad_indexes:
                index_path.write_text(json.dumps(bad_index), encoding="utf-8")
                opened: list[str] = []
                real_open = dev_check.open_repo_file

                def counted(root: Path, relative: str):
                    opened.append(relative)
                    return real_open(root, relative)

                with mock.patch.object(dev_check, "open_repo_file", side_effect=counted):
                    with self.assertRaises(dev_check.InputError):
                        dev_check.verify_static_files(repo.root, "docs/test-index.json")
                self.assertNotIn("src/input.py", opened)

            index_path.write_bytes(b" " * (dev_check.STATIC_INDEX_MAX_BYTES + 1))
            with self.assertRaisesRegex(dev_check.InputError, "exceeds 4 MiB"):
                dev_check.verify_static_files(repo.root, "docs/test-index.json")
            for unsafe in ("", "src//input.py", "src/./input.py", "src/../input.py", ".git/config", "secrets/hidden.json", "src\\input.py", "src/\x00.py", "src/\n.py", "src/\ud800.py"):
                with self.subTest(path=unsafe):
                    with self.assertRaises(dev_check.InputError):
                        dev_check.capture_static_files(repo.root, [unsafe])

            secret = repo.root / "src" / ".env.private"
            secret.write_text("secret", encoding="utf-8")
            with self.assertRaises(dev_check.InputError):
                dev_check.capture_static_files(repo.root, ["src/.env.private"])
            with self.assertRaises(dev_check.InputError):
                dev_check.verify_static_files(repo.root, "secrets/index.json")
            symlink = repo.root / "src" / "linked.py"
            symlink.symlink_to(repo.root / "src" / "input.py")
            with self.assertRaises(dev_check.InputError):
                dev_check.capture_static_files(repo.root, ["src/linked.py"])
            index_symlink = repo.root / "docs" / "linked-index.json"
            index_symlink.symlink_to(index_path)
            with self.assertRaises(dev_check.InputError):
                dev_check.verify_static_files(repo.root, "docs/linked-index.json")
            os.mkfifo(repo.root / "src" / "pipe.py")
            with self.assertRaises(dev_check.InputError):
                dev_check.capture_static_files(repo.root, ["src/pipe.py"])
            (repo.root / "src" / "folder").mkdir()
            with self.assertRaises(dev_check.InputError):
                dev_check.capture_static_files(repo.root, ["src/folder"])
            (repo.root / "src").rename(repo.root / "src-original")
            (repo.root / "src").symlink_to(repo.root / "src-original", target_is_directory=True)
            with self.assertRaises(dev_check.InputError):
                dev_check.capture_static_files(repo.root, ["src/input.py"])
        finally:
            repo.close()

    def test_capture_cannot_write_an_index_that_verify_would_reject_for_size(self) -> None:
        repo = self.make_repo()
        try:
            with mock.patch.object(dev_check, "STATIC_INDEX_MAX_ROWS", 1):
                with mock.patch.object(dev_check, "open_repo_file") as opened:
                    with self.assertRaises(dev_check.InputError):
                        dev_check.capture_static_files(repo.root, ["src/input.py", "docs/note.md"])
                    opened.assert_not_called()
            with mock.patch.object(dev_check, "STATIC_INDEX_MAX_BYTES", 32):
                with self.assertRaises(dev_check.InputError):
                    self.capture(repo)
            self.assertFalse((repo.root / "target" / "dev-check").exists())
        finally:
            repo.close()


def stat_mode(path: Path) -> tuple[int, int]:
    info = path.lstat()
    return info.st_uid, info.st_mode & 0o777


class ReceiptTests(unittest.TestCase):
    def make_repo(self, check: dict | None = None) -> TemporaryRepository:
        return TemporaryRepository(check)

    def run_profile(self, repo: TemporaryRepository, *, reuse: bool = False) -> tuple[int, dict]:
        with contextlib.redirect_stdout(io.StringIO()):
            return dev_check.run_profile(
                repo.root,
                repo.config,
                "qa",
                "fast",
                environment="local",
                reuse=reuse,
            )

    def test_symlink_and_ancestor_symlink_inputs_fail_closed_without_reading_targets_or_reusing(self) -> None:
        repo = self.make_repo()
        try:
            outside = repo.root / "target" / "external.py"
            secret_bytes = b"OUTSIDE_SENSITIVE_BYTES_SENTINEL\n"
            outside.write_bytes(secret_bytes)
            source = repo.root / "src" / "input.py"
            source.unlink()
            source.symlink_to(outside)
            real_open = os.open

            def guarded_open(path, flags, *args, **kwargs):
                candidate = Path(path)
                if not candidate.is_absolute() and kwargs.get("dir_fd") is not None:
                    descriptor_path = Path(f"/proc/self/fd/{kwargs['dir_fd']}")
                    if descriptor_path.exists():
                        candidate = Path(os.readlink(descriptor_path)) / candidate
                try:
                    if candidate.resolve(strict=False) == outside.resolve(strict=False):
                        raise AssertionError("dispatcher attempted to open symlink target contents")
                except OSError:
                    pass
                return real_open(path, flags, *args, **kwargs)

            with mock.patch.object(dev_check.os, "open", side_effect=guarded_open):
                first_status, first = self.run_profile(repo)
                self.assertEqual(first_status, 1)
                self.assertEqual(first["results"][0]["verdict"], "FAILED_INPUT_COVERAGE")
                self.assertIsNone(first["results"][0]["original_exit_code"])
                outside.write_text("this is invalid Python (\n", encoding="utf-8")
                second_status, second = self.run_profile(repo, reuse=True)
            self.assertEqual(second_status, 1)
            self.assertNotEqual(second["results"][0]["verdict"], "REUSED")
            self.assertEqual(second["results"][0]["verdict"], "FAILED_INPUT_COVERAGE")
            for report in (first, second):
                run_dir = repo.root / report["receipt_dir"]
                serialized = "\n".join(path.read_text(encoding="utf-8") for path in run_dir.iterdir() if path.is_file())
                self.assertNotIn("OUTSIDE_SENSITIVE_BYTES_SENTINEL", serialized)
                receipt = json.loads((run_dir / "python-syntax.json").read_text(encoding="utf-8"))
                self.assertFalse(receipt["reuse_eligible"])
                self.assertIsNone(receipt["original_receipt"])
        finally:
            repo.close()

        with tempfile.TemporaryDirectory(prefix="dev-check-ancestor-symlink-") as temp:
            outside_dir = Path(temp) / "external-src"
            outside_dir.mkdir()
            (outside_dir / "input.py").write_text("ANCESTOR_TARGET_SECRET_SENTINEL\n", encoding="utf-8")
            ancestor_repo = self.make_repo()
            try:
                (ancestor_repo.root / "src").rename(ancestor_repo.root / "src-original")
                (ancestor_repo.root / "src").symlink_to(outside_dir, target_is_directory=True)
                status, report = self.run_profile(ancestor_repo)
                self.assertEqual(status, 1)
                self.assertEqual(report["results"][0]["verdict"], "FAILED_INPUT_COVERAGE")
                serialized = "\n".join(
                    path.read_text(encoding="utf-8")
                    for path in (ancestor_repo.root / report["receipt_dir"]).iterdir()
                    if path.is_file()
                )
                self.assertNotIn("ANCESTOR_TARGET_SECRET_SENTINEL", serialized)
            finally:
                ancestor_repo.close()

        coverage_repo = self.make_repo()
        try:
            fifo = coverage_repo.root / "src" / "pipe.py"
            os.mkfifo(fifo)
            records, safe = dev_check.file_fingerprint(coverage_repo.root, ["src/pipe.py"])
            self.assertFalse(safe)
            self.assertEqual(records[0]["state"], "non-regular")
            with mock.patch.object(dev_check.os, "open", side_effect=PermissionError(errno.EACCES, "denied")):
                records, safe = dev_check.file_fingerprint(coverage_repo.root, ["src/input.py"])
            self.assertFalse(safe)
            self.assertEqual(records[0]["state"], "unreadable:EACCES")
        finally:
            coverage_repo.close()

    def test_failure_receipt_has_bounded_private_redacted_diagnostic_and_reviewable_facts(self) -> None:
        secret = "qa-password-sentinel-value-93"
        check = {
            "label": "diagnostic failure fixture",
            "argv": [
                sys.executable,
                "-B",
                "-c",
                "import os,sys; print('ACTUAL_FAILURE_REASON', file=sys.stderr); print(os.environ['QA_PASSWORD']); print('data/phase0/raw/provider-payload.json'); print('x' * 24000); raise SystemExit(7)",
            ],
            "cwd": ".",
            "inputs": ["src/**/*.py"],
            "reuse": True,
            "reuse_kind": "python-syntax",
            "tools": ["python3"],
            "fingerprint_env": ["QA_PASSWORD"],
            "timeout_seconds": 5,
        }
        repo = self.make_repo(check)
        output = io.StringIO()
        try:
            with mock.patch.dict(os.environ, {"QA_PASSWORD": secret}):
                with contextlib.redirect_stdout(output):
                    status, report = dev_check.run_profile(
                        repo.root, repo.config, "qa", "fast", environment="local", reuse=False
                    )
            self.assertEqual(status, 1)
            result = report["results"][0]
            self.assertEqual(result["original_exit_code"], 7)
            metadata = result["diagnostic"]
            diagnostic_path = repo.root / metadata["path"]
            diagnostic = diagnostic_path.read_bytes()
            self.assertEqual(stat_mode(diagnostic_path)[1], 0o600)
            self.assertLessEqual(len(diagnostic), dev_check.DIAGNOSTIC_MAX_BYTES)
            self.assertTrue(metadata["truncated"])
            self.assertEqual(metadata["sha256"], hashlib.sha256(diagnostic).hexdigest())
            self.assertIn(b"ACTUAL_FAILURE_REASON", diagnostic)
            self.assertIn(b"[provider-data-path]", diagnostic)
            self.assertNotIn(b"data/phase0/raw/provider-payload.json", diagnostic)
            self.assertNotIn(secret.encode(), diagnostic)
            self.assertIn(metadata["path"], output.getvalue())
            receipt = json.loads((repo.root / report["receipt_dir"] / "python-syntax.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["original_exit_code"], 7)
            self.assertEqual(receipt["diagnostic"]["sha256"], metadata["sha256"])
            self.assertEqual(receipt["tool_facts"]["python3"]["version"], dev_check.tool_version("python3", dev_check.load_config(ROOT)["tools"]["python3"])["version"])
            self.assertEqual(receipt["environment_facts"]["QA_PASSWORD"], {"present": True, "value": "<redacted>"})
            self.assertNotIn(secret, json.dumps(receipt))
        finally:
            repo.close()

    def test_same_inputs_reuse_original_receipt_without_running_child_again(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-reuse-") as temp:
            count_path = Path(temp) / "target" / "call-count.txt"
            count_path.parent.mkdir(parents=True)
            check = {
                "label": "counted deterministic syntax",
                "argv": [
                    sys.executable,
                    "-B",
                    "-c",
                    "import ast,pathlib,sys; ast.parse(pathlib.Path(sys.argv[1]).read_text()); p=pathlib.Path(sys.argv[2]); p.write_text(str(int(p.read_text())+1) if p.exists() else '1')",
                    "src/input.py",
                    str(count_path),
                ],
                "cwd": ".",
                "inputs": ["src/**/*.py", "Cargo.lock", "settings.json"],
                "reuse": True,
                "reuse_kind": "python-syntax",
                "tools": ["python3"],
                "timeout_seconds": 20,
            }
            repo = self.make_repo(check)
            try:
                first_status, first = self.run_profile(repo)
                self.assertEqual(first_status, 0)
                self.assertEqual(count_path.read_text(encoding="utf-8"), "1")
                first_receipt = first["receipt_dir"] + "/python-syntax.json"
                first_data = json.loads((repo.root / first_receipt).read_text(encoding="utf-8"))
                self.assertEqual(first_data["verdict"], "PASS")
                self.assertTrue(first_data["reuse_eligible"])

                second_status, second = self.run_profile(repo, reuse=True)
                self.assertEqual(second_status, 0)
                self.assertEqual(second["results"][0]["verdict"], "REUSED")
                self.assertEqual(count_path.read_text(encoding="utf-8"), "1")
                reused_receipt = json.loads(
                    (repo.root / second["receipt_dir"] / "python-syntax.json").read_text(encoding="utf-8")
                )
                self.assertEqual(reused_receipt["verdict"], "REUSED")
                self.assertEqual(reused_receipt["original_receipt"], first_receipt)
                self.assertEqual(reused_receipt["original_target_head"], first_data["target_head"])
                self.assertFalse(reused_receipt["reuse_eligible"])
                self.assertEqual(stat_mode(repo.root / "target" / "dev-check" / first["run_id"])[1], 0o700)
                self.assertEqual(stat_mode(repo.root / first_receipt)[1], 0o600)
            finally:
                repo.close()

    def test_each_declared_input_tool_env_argv_cwd_and_config_change_invalidates(self) -> None:
        repo = self.make_repo()
        try:
            check = repo.config["checks"]["python-syntax"]
            changes = dev_check.collect_changes(repo.root, "HEAD")
            tools = {"python3": {"path": sys.executable, "version": "3.12.13", "ok": True}}
            argv = [sys.executable, "-B", "-c", "pass"]
            cwd = repo.root
            with mock.patch.dict(os.environ, {"DEV_CHECK_TEST_ENV": "one"}):
                original, _, _ = dev_check.fingerprint(repo.root, "python-syntax", check, argv, cwd, changes, tools)
                (repo.root / "docs" / "note.md").write_text("unrelated docs change\n", encoding="utf-8")
                unchanged_docs, _, _ = dev_check.fingerprint(repo.root, "python-syntax", check, argv, cwd, changes, tools)
                self.assertEqual(original, unchanged_docs)

                (repo.root / "src" / "input.py").write_text("value = 2\n", encoding="utf-8")
                source_change, _, _ = dev_check.fingerprint(repo.root, "python-syntax", check, argv, cwd, changes, tools)
                self.assertNotEqual(original, source_change)
                (repo.root / "src" / "input.py").write_text("value = 1\n", encoding="utf-8")

                (repo.root / "Cargo.lock").write_text("lock-version = 2\n", encoding="utf-8")
                lock_change, _, _ = dev_check.fingerprint(repo.root, "python-syntax", check, argv, cwd, changes, tools)
                self.assertNotEqual(original, lock_change)
                (repo.root / "Cargo.lock").write_text("lock-version = 1\n", encoding="utf-8")

                config_file = repo.root / "scripts" / "qa" / "check-profiles.json"
                old_config = config_file.read_text(encoding="utf-8")
                config_file.write_text(old_config + " ", encoding="utf-8")
                config_change, _, _ = dev_check.fingerprint(repo.root, "python-syntax", check, argv, cwd, changes, tools)
                self.assertNotEqual(original, config_change)
                config_file.write_text(old_config, encoding="utf-8")

                tool_change, _, _ = dev_check.fingerprint(
                    repo.root,
                    "python-syntax",
                    check,
                    argv,
                    cwd,
                    changes,
                    {"python3": {"path": sys.executable, "version": "3.12.14", "ok": True}},
                )
                self.assertNotEqual(original, tool_change)

                with mock.patch.dict(os.environ, {"DEV_CHECK_TEST_ENV": "two"}):
                    env_change, _, _ = dev_check.fingerprint(repo.root, "python-syntax", check, argv, cwd, changes, tools)
                self.assertNotEqual(original, env_change)

                argv_change, _, _ = dev_check.fingerprint(repo.root, "python-syntax", check, argv + ["new-arg"], cwd, changes, tools)
                self.assertNotEqual(original, argv_change)
                cwd_change, _, _ = dev_check.fingerprint(repo.root, "python-syntax", check, argv, repo.root / "src", changes, tools)
                self.assertNotEqual(original, cwd_change)
                ci_change, _, _ = dev_check.fingerprint(repo.root, "python-syntax", check, argv, cwd, changes, tools, "ci")
                self.assertNotEqual(original, ci_change)
        finally:
            repo.close()

    def test_unrelated_docs_do_not_invalidate_rust_formatter_fingerprint(self) -> None:
        repo = self.make_repo()
        try:
            rust_file = repo.root / "src" / "lib.rs"
            rust_file.write_text("pub fn stable() {}\n", encoding="utf-8")
            changes = dev_check.collect_changes(repo.root, "HEAD")
            check = copy.deepcopy(dev_check.load_config(ROOT)["checks"]["cargo-format"])
            argv = [str(part) for part in check["argv"]]
            tools = {
                "cargo": {"path": "/fake/cargo", "version": "1.97.1", "ok": True},
                "rustfmt": {"path": "/fake/rustfmt", "version": "1.97.1", "ok": True},
            }
            original, _, safe = dev_check.fingerprint(repo.root, "cargo-format", check, argv, repo.root, changes, tools)
            self.assertTrue(safe)
            (repo.root / "docs" / "note.md").write_text("unrelated documentation edit\n", encoding="utf-8")
            docs_only, _, docs_safe = dev_check.fingerprint(repo.root, "cargo-format", check, argv, repo.root, changes, tools)
            self.assertTrue(docs_safe)
            self.assertEqual(original, docs_only)
        finally:
            repo.close()

    def test_deleted_only_syntax_input_is_an_explicit_skip_not_a_pass(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-deleted-syntax-") as temp:
            sentinel = Path(temp) / "child-started"
            check = {
                "label": "changed Python AST syntax",
                "argv": [sys.executable, "-B", "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('started')", str(sentinel), "{changed_python}"],
                "cwd": ".",
                "changed_patterns": ["src/**/*.py"],
                "inputs": ["src/**/*.py"],
                "reuse": True,
                "reuse_kind": "python-syntax",
                "tools": ["python3"],
                "timeout_seconds": 5,
            }
            repo = self.make_repo(check)
            repo.config["profiles"]["qa"]["fast"] = ["python-syntax"]
            repo.write_config()
            (repo.root / "src" / "input.py").unlink()
            try:
                tombstones, coverage_safe = dev_check.file_fingerprint(repo.root, ["src/input.py"])
                self.assertTrue(coverage_safe)
                self.assertEqual(tombstones, [{"path": "src/input.py", "state": "missing"}])
                status, report = self.run_profile(repo)
                self.assertEqual(status, 0)
                self.assertEqual(report["status"], "PASS_WITH_SKIPS")
                self.assertEqual(report["results"][0]["verdict"], "SKIPPED_NO_APPLICABLE_INPUT")
                self.assertFalse(sentinel.exists())
                receipt = json.loads((repo.root / report["receipt_dir"] / "python-syntax.json").read_text(encoding="utf-8"))
                self.assertEqual(receipt["verdict"], "SKIPPED_NO_APPLICABLE_INPUT")
                self.assertFalse(receipt["reuse_eligible"])
            finally:
                repo.close()

    def test_failed_partial_corrupt_runtime_timeout_and_source_mutation_receipts_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-receipt-reject-") as temp:
            repo_root = Path(temp)
            (repo_root / "scripts" / "qa").mkdir(parents=True)
            (repo_root / "src").mkdir()
            shutil.copyfile(SCRIPT, repo_root / "scripts" / "qa" / "dev-check.py")
            (repo_root / "src" / "input.py").write_text("value = 1\n", encoding="utf-8")
            (repo_root / "target").mkdir(mode=0o700)
            os.chmod(repo_root / "target", 0o700)
            command(["git", "init", "-q"], repo_root)
            command(["git", "config", "user.email", "dev-check@example.invalid"], repo_root)
            command(["git", "config", "user.name", "dev-check-test"], repo_root)
            command(["git", "add", "."], repo_root)
            command(["git", "commit", "-qm", "baseline"], repo_root)
            base_config = {
                "schema_version": 1,
                "dispatcher_version": "test",
                "common_patterns": [],
                "path_rules": [],
                "tools": {},
                "profiles": {"qa": {"description": "test", "fast": ["python-syntax"], "focused": [], "integration": []}},
                "checks": {},
                "integration_requirements": {},
                "integration_plans": {},
            }
            (repo_root / "scripts" / "qa" / "check-profiles.json").write_text(
                json.dumps(base_config), encoding="utf-8"
            )
            changes = dev_check.collect_changes(repo_root, "HEAD")
            check = {
                "label": "timeout",
                "argv": [sys.executable, "-B", "-c", "import time; time.sleep(2)"],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": True,
                "reuse_kind": "python-syntax",
                "tools": [],
                "timeout_seconds": 0.02,
            }
            timed = dev_check.execute_check(
                repo_root, "python-syntax", check, check["argv"], repo_root, changes, {}, reuse=False
            )
            self.assertEqual(timed["verdict"], "FAILED_TIMEOUT")
            self.assertTrue(timed["timed_out"])
            run_id, run_dir = dev_check.make_run_dir(repo_root)
            dev_check.persist_run(repo_root, run_id, run_dir, "qa", "fast", "local", command(["git", "rev-parse", "HEAD"], repo_root), [timed], ["python-syntax"], False)
            self.assertIsNone(dev_check.find_reusable_receipt(repo_root, "python-syntax", timed["input_fingerprint"]))

            mutation_check = {
                **check,
                "label": "mutates source",
                "argv": [sys.executable, "-B", "-c", "import pathlib; pathlib.Path('src/input.py').write_text('value = 2\\n')"],
                "timeout_seconds": 5,
            }
            mutation = dev_check.execute_check(
                repo_root, "python-syntax", mutation_check, mutation_check["argv"], repo_root, changes, {}, reuse=False
            )
            self.assertEqual(mutation["original_exit_code"], 0)
            self.assertEqual(mutation["verdict"], "FAILED_INPUT_CHANGED")
            self.assertFalse(mutation["inputs_stable"])

            for verdict, eligible, runtime, partial in (
                ("FAILED", False, False, False),
                ("PASS", True, True, False),
                ("PASS", True, False, True),
            ):
                payload = {
                    "schema_version": 1,
                    "check_id": "python-syntax",
                    "input_fingerprint": "a" * 64,
                    "verdict": verdict,
                    "original_exit_code": 0 if verdict == "PASS" else 1,
                    "reuse_eligible": eligible,
                    "timed_out": False,
                    "inputs_stable": True,
                    "runtime_dependent": runtime,
                    "partial": partial,
                    "target_head": "b" * 40,
                    "run_id": "test-run",
                    "argv": ["python3"],
                    "cwd": str(repo_root),
                    "started_at": "2026-10-13T00:00:00Z",
                    "completed_at": "2026-10-13T00:00:01Z",
                    "duration_ms": 1000,
                    "evidence_paths": [],
                    "reuse_kind": "python-syntax",
                }
                manifest = {"schema_version": 1, "complete": True, "status": "PASS", "run_id": "test-run", "target_head": "b" * 40, "results": [{"check_id": "python-syntax", "verdict": "PASS"}]}
                self.assertFalse(dev_check.receipt_valid(payload, check_id="python-syntax", expected_fingerprint="a" * 64, run_manifest=manifest))
            corrupt = {"not": "a receipt"}
            self.assertFalse(dev_check.receipt_valid(corrupt, check_id="python-syntax", expected_fingerprint="a" * 64, run_manifest={}))
            malformed_id, malformed_dir = dev_check.make_run_dir(repo_root)
            dev_check.write_private_json(
                malformed_dir / "run.json",
                {
                    "schema_version": 1,
                    "run_id": malformed_id,
                    "complete": True,
                    "status": "PASS",
                    "target_head": command(["git", "rev-parse", "HEAD"], repo_root),
                    "results": [{"check_id": "python-syntax", "verdict": "PASS"}],
                },
            )
            malformed_path = malformed_dir / "python-syntax.json"
            malformed_path.write_text("{not-json", encoding="utf-8")
            os.chmod(malformed_path, 0o600)
            self.assertIsNone(dev_check.find_reusable_receipt(repo_root, "python-syntax", "a" * 64))

    def test_failed_first_check_stops_later_child_and_keeps_original_exit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="dev-check-first-failure-") as temp:
            later = Path(temp) / "later-started"
            first = {
                "label": "first failure",
                "argv": [sys.executable, "-B", "-c", "raise SystemExit(7)"],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": False,
                "tools": [],
                "timeout_seconds": 5,
            }
            repo = self.make_repo(first)
            repo.config["profiles"]["qa"]["fast"].append("second")
            repo.config["checks"]["second"] = {
                "label": "must not start",
                "argv": [sys.executable, "-B", "-c", "import pathlib,sys; pathlib.Path(sys.argv[1]).write_text('started')", str(later)],
                "cwd": ".",
                "inputs": ["src/**/*.py"],
                "reuse": False,
                "tools": [],
                "timeout_seconds": 5,
            }
            repo.write_config()
            try:
                status, report = self.run_profile(repo)
                self.assertEqual(status, 1)
                self.assertEqual(len(report["results"]), 1)
                self.assertEqual(report["results"][0]["original_exit_code"], 7)
                self.assertEqual(report["first_failure"]["verdict"], "FAILED")
                self.assertFalse(later.exists())
                manifest = json.loads((repo.root / report["receipt_dir"] / "run.json").read_text(encoding="utf-8"))
                self.assertEqual(manifest["status"], "PARTIAL")
            finally:
                repo.close()


if __name__ == "__main__":
    unittest.main()

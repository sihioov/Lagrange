from __future__ import annotations

from copy import deepcopy
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import paper_d1_cache
    from .test_ci_contract import PAPER_D1_CACHE_MANUAL, assert_ci_deleted_event_guards, load_workflow
else:
    import paper_d1_cache
    from test_ci_contract import PAPER_D1_CACHE_MANUAL, assert_ci_deleted_event_guards, load_workflow


class CacheHandoffTests(unittest.TestCase):
    nonce = "8" * 32
    payload = b"public compiler metadata and artifacts"

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temp = Path(temporary.name)
        self.runner = self.temp / "runner"
        self.runner.mkdir(mode=0o700)
        self.owner = os.geteuid()
        fixture_owner = patch.object(paper_d1_cache, "FIXTURE_OWNER", self.owner)
        fixture_owner.start()
        self.addCleanup(fixture_owner.stop)

    def create_fixture_result(self, status: str):
        state = self.temp / f"lagrange-paper-fixture-build-{self.nonce}"
        state.mkdir(mode=0o700)
        result = state / "paper-d1-cache"
        result.mkdir(mode=0o700)
        (result / "result").write_text(status + "\n", encoding="ascii")
        (result / "cache.bin").write_bytes(self.payload)
        return result

    def test_exact_bytes_round_trip_without_precreating_fixture_state(self):
        (self.runner / "cache.bin").write_bytes(self.payload)
        paper_d1_cache.stage_import(self.temp, self.nonce, self.runner, self.owner)
        staged = self.temp / f"lagrange-paper-d1-cache-{self.nonce}" / "cache.bin"
        self.assertEqual(staged.read_bytes(), self.payload)
        self.assertEqual(staged.stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.temp / f"lagrange-paper-fixture-build-{self.nonce}").exists())

        self.create_fixture_result("miss")
        (self.runner / "cache.bin").unlink()
        digest = paper_d1_cache.export_cache(self.temp, self.nonce, self.runner, self.owner)
        self.assertEqual(digest, hashlib.sha256(self.payload).hexdigest())
        self.assertEqual((self.runner / "cache.bin").read_bytes(), self.payload)
        paper_d1_cache.verify_cache(self.runner, digest)
        with self.assertRaises(ValueError):
            paper_d1_cache.verify_cache(self.runner, "0" * 64)

    def test_nonregular_aliased_empty_and_oversized_files_never_publish(self):
        unrelated = self.temp / "unrelated"
        unrelated.write_bytes(self.payload)
        source = self.runner / "cache.bin"
        for kind in ("symlink", "hardlink", "fifo", "directory", "oversized", "empty"):
            with self.subTest(kind=kind):
                if kind == "symlink":
                    source.symlink_to(unrelated)
                elif kind == "hardlink":
                    os.link(unrelated, source)
                elif kind == "fifo":
                    os.mkfifo(source)
                elif kind == "directory":
                    source.mkdir()
                else:
                    with source.open("wb") as stream:
                        if kind == "oversized":
                            stream.truncate(paper_d1_cache.CACHE_LIMIT + 1)
                with self.assertRaises((OSError, ValueError)):
                    paper_d1_cache.stage_import(self.temp, self.nonce, self.runner, self.owner)
                staged = self.temp / f"lagrange-paper-d1-cache-{self.nonce}"
                self.assertEqual(list(staged.iterdir()), [])
                with self.assertRaises((OSError, ValueError)):
                    paper_d1_cache.verify_cache(self.runner, hashlib.sha256(self.payload).hexdigest())
                staged.rmdir()
                if kind == "directory":
                    source.rmdir()
                else:
                    source.unlink()
        self.assertEqual(unrelated.read_bytes(), self.payload)

    def test_symlink_directory_and_extra_files_are_rejected(self):
        link = self.temp / "runner-link"
        link.symlink_to(self.runner, target_is_directory=True)
        (self.runner / "cache.bin").write_bytes(self.payload)
        with self.assertRaises(OSError):
            paper_d1_cache.stage_import(self.temp, self.nonce, link, self.owner)
        (self.runner / "result").write_text("must never transfer", encoding="ascii")
        with self.assertRaises(ValueError):
            paper_d1_cache.stage_import(self.temp, self.nonce, self.runner, self.owner)
        with self.assertRaises(ValueError):
            paper_d1_cache.verify_cache(self.runner, hashlib.sha256(self.payload).hexdigest())

    def test_only_newly_compiled_miss_is_exported(self):
        result = self.create_fixture_result("hit")
        for status in ("hit", "invalid", "unavailable", "unknown"):
            with self.subTest(status=status):
                (result / "result").write_text(status + "\n", encoding="ascii")
                with self.assertRaises(ValueError):
                    paper_d1_cache.export_cache(self.temp, self.nonce, self.runner, self.owner)
                self.assertEqual(list(self.runner.iterdir()), [])
        (result / "result").write_text("miss\n", encoding="ascii")
        (result / "receipt.json").touch()
        with self.assertRaises(ValueError):
            paper_d1_cache.export_cache(self.temp, self.nonce, self.runner, self.owner)


class HostedCacheTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.workflow = load_workflow("ci.yml")
        cls.jobs = cls.workflow["jobs"]
        cls.full = {step.get("id"): step for step in cls.jobs["paper-image-integration"]["steps"]}
        cls.saver = cls.jobs["paper-d1-cache-save"]
        cls.save_steps = {step.get("id"): step for step in cls.saver["steps"]}

    def test_save_requires_the_entire_existing_workflow_to_pass(self):
        self.assertEqual(
            set(self.saver["needs"]) | set(self.jobs["required"]["needs"]),
            set(self.jobs) - {"paper-d1-cache-save"},
        )
        self.assertIn("!cancelled()", self.saver["if"])
        self.assertIn(PAPER_D1_CACHE_MANUAL, self.saver["if"])
        for dependency in self.saver["needs"]:
            self.assertIn(f"needs.{dependency}.result == 'success'", self.saver["if"])
        self.assertNotIn("paper-d1-cache-save", self.jobs["required"]["needs"])
        self.assertEqual(
            self.save_steps["paper-d1-cache-verify"]["if"],
            "${{ steps.paper-d1-cache-download.outcome == 'success' }}",
        )
        self.assertEqual(
            self.save_steps["paper-d1-cache-save"]["if"],
            "${{ steps.paper-d1-cache-verify.outputs.verified == 'true' }}",
        )

    def test_experiment_is_manual_only_and_keeps_both_real_paper_invocations(self):
        settings = self.workflow["on"]["workflow_dispatch"]["inputs"]["paper_d1_cache"]
        self.assertEqual(settings["type"], "boolean")
        self.assertEqual(settings["default"], "false")
        self.assertEqual(self.full["paper-d1-cache-key"]["if"], "${{ " + PAPER_D1_CACHE_MANUAL + " }}")
        self.assertEqual(
            self.full["paper-d1-cache-restore"]["if"],
            "${{ steps.paper-d1-cache-key.outputs.key != '' }}",
        )
        images = self.full["paper-images"]
        self.assertNotIn("if", images)
        self.assertEqual(images["env"]["PAPER_D1_CACHE_ENABLED"],
                         "${{ steps.paper-d1-cache-key.outputs.key != '' }}")
        self.assertIn('&& [ "$PAPER_D1_RESTORE_HIT" = true ]', images["run"])
        self.assertLess(images["run"].index("build-paper-fixture-images.sh"),
                        images["run"].index("owner-beta-paper-genuine-fixture.py"))
        self.assertLess(images["run"].index("owner-beta-paper-genuine-fixture.py"),
                        images["run"].index("PAPER_D1_CACHE_RESULT"))
        for job_id, job in self.jobs.items():
            if job_id != "paper-image-integration":
                self.assertNotIn("--paper-d1-cache", "\n".join(
                    step.get("run", "") for step in job["steps"]
                ))

    def test_saver_guard_rejects_broadened_trust_or_success_conditions(self):
        for requirement in ("!cancelled()", "inputs.paper_d1_cache",
                            "github.event_name == 'workflow_dispatch'",
                            "github.repository == 'sihioov/Lagrange'",
                            *(f"needs.{job}.result == 'success'" for job in self.saver["needs"])):
            with self.subTest(requirement=requirement):
                changed = deepcopy(self.workflow)
                changed["jobs"]["paper-d1-cache-save"]["if"] = self.saver["if"].replace(requirement, "true")
                with self.assertRaisesRegex(AssertionError, "paper-d1-cache-save"):
                    assert_ci_deleted_event_guards(changed)

    def test_experiment_key_checks_ascii_and_actual_checkout_revision(self):
        validator = self.full["paper-d1-cache-key"]
        self.assertIn("inputs.cache_epoch", validator["env"]["CACHE_EPOCH_INPUT"])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.invalid",
                            "commit", "-q", "--allow-empty", "-m", "fixture"], cwd=root, check=True)
            sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
            runner_temp = root / "runner"
            runner_temp.mkdir()
            output = root / "output"
            for epoch, supplied_sha, arch, expected in [
                ("epoch_1.2-good", sha, "X64", True),
                ("different", "0" * 40, "X64", False),
                ("different", sha, "ARM64", False),
                ("époch", sha, "X64", False),
                ("bad\nkey", sha, "X64", False),
                ("a" * 65, sha, "X64", False),
            ]:
                with self.subTest(epoch=epoch, sha=supplied_sha, arch=arch):
                    output.write_text("")
                    result = subprocess.run(
                        ["bash", "-eu", "-c", validator["run"]],
                        cwd=root,
                        env={**os.environ, "CACHE_EPOCH_INPUT": epoch, "GITHUB_SHA": supplied_sha,
                             "RUNNER_OS": "Linux", "RUNNER_ARCH": arch,
                             "GITHUB_OUTPUT": str(output), "RUNNER_TEMP": str(runner_temp)},
                        capture_output=True, text=True, timeout=5,
                    )
                    self.assertEqual(result.returncode == 0, expected)
                    cache_dir = runner_temp / "lagrange-paper-d1-cache"
                    if expected:
                        self.assertEqual(output.read_text(),
                                         f"key=paper-d1-polars-core-v1-ubuntu-24.04-Linux-X64-{sha}-{epoch}\n")
                        self.assertEqual(cache_dir.stat().st_mode & 0o777, 0o700)
                        cache_dir.rmdir()
                    else:
                        self.assertEqual(output.read_text(), "")
                        self.assertFalse(cache_dir.exists())


if __name__ == "__main__":
    unittest.main()

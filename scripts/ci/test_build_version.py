from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

try:
    from . import build_version
except ImportError:  # Supports `pytest scripts/ci/test_build_version.py` as a bare file.
    import build_version


ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "scripts/ci/build_version.py"


def reserve_in_worker(args: tuple[str, str, str, str]) -> int:
    ledger, checkout, version, sha = args
    return build_version.reserve_rc_ordinal(ledger, Path(checkout), version, sha)


class GitRepo:
    def __init__(self, root: Path, version: str = "1.2.0", branch: str = "develop") -> None:
        self.root = root
        self.root.mkdir(parents=True)
        self.git("init", "-b", branch)
        self.git("config", "user.name", "Build Version Tests")
        self.git("config", "user.email", "build-version@example.invalid")
        self.write("package.json", json.dumps({"name": "fixture", "version": version}) + "\n")
        self.initial_sha = self.commit("initial package")

    def git(self, *args: str, check: bool = True) -> str:
        result = subprocess.run(
            ["git", *args], cwd=self.root, text=True, capture_output=True, check=False
        )
        if check and result.returncode:
            raise AssertionError(f"git {args!r} failed: {result.stderr}")
        return result.stdout.strip()

    def write(self, name: str, contents: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(contents, encoding="utf-8")

    def commit(self, message: str) -> str:
        self.git("add", "--all")
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def add_commit(self, name: str, contents: str, message: str) -> str:
        self.write(name, contents)
        return self.commit(message)

    def ledger(self, name: str = "rc.sqlite") -> Path:
        directory = self.root.parent / "private-ledger"
        directory.mkdir(exist_ok=True, mode=0o700)
        directory.chmod(0o700)
        return directory / name


def run_cli(repo: GitRepo, *args: str, event_file: Path | None = None) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(CLI), "--repo-root", str(repo.root), *args]
    if event_file is not None:
        command.extend(("--event-file", str(event_file)))
    return subprocess.run(command, text=True, capture_output=True, check=False)


class BuildVersionTests(unittest.TestCase):
    def test_fixture_versions_are_valid_semver_with_expected_precedence(self) -> None:
        sha_dev = "1b093af2" + "0" * 32
        sha_qa = "2c093af3" + "0" * 32
        sha_prod = "3d093af4" + "0" * 32
        dev = build_version.format_version(build_version.Stage.DEV, "1.2.0", sha_dev)
        qa = build_version.format_version(build_version.Stage.QA, "1.2.0", sha_qa, 1)
        production = build_version.format_version(build_version.Stage.PRODUCTION, "1.2.0", sha_prod)
        self.assertEqual(dev, "1.2.0-dev+g1b093af2")
        self.assertEqual(qa, "1.2.0-rc.1+g2c093af3")
        self.assertEqual(production, "1.2.0+g3d093af4")
        for value in (dev, qa, production):
            build_version.parse_semver(value)
        self.assertLess(build_version.compare_precedence(dev, qa), 0)
        self.assertLess(build_version.compare_precedence(qa, production), 0)
        self.assertEqual(
            build_version.compare_precedence("1.2.0-dev+g11111111", "1.2.0-dev+g22222222"),
            0,
        )

    def test_malformed_semver_and_full_sha_are_rejected(self) -> None:
        for value in (
            "1.2.0-rc.01+g2c093af3",
            "01.2.0-dev+g1b093af2",
        ):
            with self.subTest(value=value), self.assertRaises(build_version.BuildVersionError):
                build_version.parse_semver(value)
        for value in ("a" * 39, "A" * 40, "g" * 40, "0" * 41, "0" * 63):
            with self.subTest(value=value), self.assertRaises(build_version.BuildVersionError):
                build_version.validate_full_sha(value)
        for value in ("1.2", "01.2.0", "1.2.0-rc.1", "1.2.0+build"):
            with self.subTest(value=value), self.assertRaises(build_version.BuildVersionError):
                build_version.parse_package_version(value)
        with self.assertRaises(build_version.BuildVersionError):
            build_version.format_version(build_version.Stage.DEV, "1.2.0", "a" * 39)

    def test_dev_cli_uses_checked_out_sha_and_emits_stable_json(self) -> None:
        with tempfile.TemporaryDirectory(prefix="build version dev ") as temporary:
            repo = GitRepo(Path(temporary) / "repo")
            result = run_cli(
                repo,
                "--stage", "dev",
                "--source-ref", "refs/heads/develop",
                "--github-run-id", "47986450512",
                "--github-run-attempt", "2",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            record = json.loads(result.stdout)
            self.assertEqual(
                record,
                {
                    "github": {"run_attempt": 2, "run_id": 47986450512},
                    "qa": None,
                    "schema_version": 1,
                    "source": {"ref": "refs/heads/develop", "sha": repo.initial_sha},
                    "stage": "dev",
                    "version": f"1.2.0-dev+g{repo.initial_sha[:8]}",
                },
            )
            self.assertEqual(result.stderr, "")

    def test_dev_rejects_ref_label_that_points_at_another_commit(self) -> None:
        with tempfile.TemporaryDirectory(prefix="build version wrong ref ") as temporary:
            repo = GitRepo(Path(temporary) / "repo")
            repo.git("switch", "-c", "feature/123-change")
            repo.add_commit("change.txt", "feature\n", "feature change")
            repo.git("switch", "develop")
            result = run_cli(
                repo,
                "--stage", "dev",
                "--source-ref", "refs/heads/feature/123-change",
                "--github-run-id", "1",
                "--github-run-attempt", "1",
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("does not identify checked-out HEAD", result.stderr)
            self.assertEqual(result.stdout, "")

    def test_package_version_must_match_the_checked_out_git_blob(self) -> None:
        with tempfile.TemporaryDirectory(prefix="build version package blob ") as temporary:
            repo = GitRepo(Path(temporary) / "repo")
            repo.write("package.json", json.dumps({"name": "fixture", "version": "9.9.9"}) + "\n")
            result = run_cli(
                repo,
                "--stage", "dev",
                "--source-ref", "refs/heads/develop",
                "--github-run-id", "3",
                "--github-run-attempt", "1",
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("does not match checked-out HEAD", result.stderr)
            self.assertEqual(result.stdout, "")

    def test_detached_pull_merge_ref_requires_matching_event_parents(self) -> None:
        with tempfile.TemporaryDirectory(prefix="build version pull merge ") as temporary:
            repo = GitRepo(Path(temporary) / "repo", branch="main")
            base_sha = repo.initial_sha
            repo.git("switch", "-c", "feature/123")
            head_sha = repo.add_commit("feature.txt", "feature\n", "feature")
            repo.git("switch", "main")
            repo.git("merge", "--no-ff", "feature/123", "-m", "PR merge")
            merge_sha = repo.git("rev-parse", "HEAD")
            repo.git("update-ref", "refs/remotes/pull/123/merge", merge_sha)
            repo.git("checkout", "--detach", merge_sha)
            event_file = Path(temporary) / "event.json"
            event_file.write_text(json.dumps({
                "number": 123,
                "pull_request": {
                    "number": 123,
                    "base": {"sha": base_sha},
                    "head": {"sha": head_sha},
                    "merge_commit_sha": merge_sha,
                },
            }), encoding="utf-8")
            result = run_cli(
                repo,
                "--stage", "dev",
                "--source-ref", "refs/pull/123/merge",
                "--github-run-id", "7",
                "--github-run-attempt", "1",
                event_file=event_file,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            record = json.loads(result.stdout)
            self.assertEqual(record["source"], {"ref": "refs/pull/123/merge", "sha": merge_sha})

            # Explicit-SHA checkout can be detached after the server-side PR ref advances.
            repo.git("update-ref", "-d", "refs/remotes/pull/123/merge")
            explicit_sha = run_cli(
                repo,
                "--stage", "dev",
                "--source-ref", "refs/pull/123/merge",
                "--github-run-id", "8",
                "--github-run-attempt", "1",
                event_file=event_file,
            )
            self.assertEqual(explicit_sha.returncode, 0, explicit_sha.stderr)

            event = json.loads(event_file.read_text(encoding="utf-8"))
            event["pull_request"]["head"]["sha"] = base_sha
            event_file.write_text(json.dumps(event), encoding="utf-8")
            mismatched = run_cli(
                repo,
                "--stage", "dev",
                "--source-ref", "refs/pull/123/merge",
                "--github-run-id", "7",
                "--github-run-attempt", "1",
                event_file=event_file,
            )
            self.assertEqual(mismatched.returncode, 2)
            self.assertIn("merge commit parents", mismatched.stderr)

    def test_push_event_proves_original_sha_after_branch_advances(self) -> None:
        with tempfile.TemporaryDirectory(prefix="build version branch rerun ") as temporary:
            repo = GitRepo(Path(temporary) / "repo")
            original_sha = repo.initial_sha
            repo.add_commit("advance.txt", "newer\n", "advance develop")
            repo.git("checkout", "--detach", original_sha)
            event_file = Path(temporary) / "push.json"
            event_file.write_text(json.dumps({
                "ref": "refs/heads/develop",
                "before": original_sha,
                "after": original_sha,
                "deleted": False,
            }), encoding="utf-8")
            result = run_cli(
                repo,
                "--stage", "dev",
                "--source-ref", "refs/heads/develop",
                "--github-run-id", "30",
                "--github-run-attempt", "2",
                event_file=event_file,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)["source"]["sha"], original_sha)

            release_sha = repo.git("rev-parse", "refs/heads/develop")
            repo.git("checkout", "-b", "release/1.2.0", release_sha)
            repo.add_commit("release-fix.txt", "later\n", "advance release")
            repo.git("checkout", "--detach", release_sha)
            qa_event = Path(temporary) / "qa-push.json"
            qa_event.write_text(json.dumps({
                "ref": "refs/heads/release/1.2.0",
                "before": release_sha,
                "after": release_sha,
                "deleted": False,
            }), encoding="utf-8")
            qa = run_cli(
                repo,
                "--stage", "qa",
                "--source-ref", "refs/heads/release/1.2.0",
                "--github-run-id", "31",
                "--github-run-attempt", "2",
                "--rc-ledger", str(repo.ledger()),
                event_file=qa_event,
            )
            self.assertEqual(qa.returncode, 0, qa.stderr)
            self.assertEqual(json.loads(qa.stdout)["qa"], {"ordinal": 1})

            event = json.loads(qa_event.read_text(encoding="utf-8"))
            event["after"] = original_sha
            qa_event.write_text(json.dumps(event), encoding="utf-8")
            wrong_sha = run_cli(
                repo,
                "--stage", "qa",
                "--source-ref", "refs/heads/release/1.2.0",
                "--github-run-id", "32",
                "--github-run-attempt", "1",
                "--rc-ledger", str(repo.ledger()),
                event_file=qa_event,
            )
            self.assertEqual(wrong_sha.returncode, 2)
            self.assertIn("after SHA does not match", wrong_sha.stderr)

    def test_qa_branch_version_and_retries_share_candidate_ordinal(self) -> None:
        with tempfile.TemporaryDirectory(prefix="build version qa ") as temporary:
            repo = GitRepo(Path(temporary) / "repo")
            repo.git("switch", "-c", "release/1.2.0")
            ledger = repo.ledger()
            common = (
                "--stage", "qa",
                "--source-ref", "refs/heads/release/1.2.0",
                "--rc-ledger", str(ledger),
            )
            first = run_cli(repo, *common, "--github-run-id", "10", "--github-run-attempt", "1")
            retry = run_cli(repo, *common, "--github-run-id", "11", "--github-run-attempt", "2")
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(retry.returncode, 0, retry.stderr)
            first_record = json.loads(first.stdout)
            retry_record = json.loads(retry.stdout)
            self.assertEqual(first_record["version"], f"1.2.0-rc.1+g{repo.initial_sha[:8]}")
            self.assertEqual(retry_record["version"], first_record["version"])
            self.assertEqual(first_record["qa"], {"ordinal": 1})
            self.assertEqual(retry_record["qa"], {"ordinal": 1})
            self.assertNotEqual(first_record["github"], retry_record["github"])

            next_sha = repo.add_commit("qa-fix.txt", "fix\n", "QA fix")
            next_result = run_cli(
                repo, *common, "--github-run-id", "12", "--github-run-attempt", "1"
            )
            self.assertEqual(next_result.returncode, 0, next_result.stderr)
            next_record = json.loads(next_result.stdout)
            self.assertEqual(next_record["source"]["sha"], next_sha)
            self.assertEqual(next_record["qa"], {"ordinal": 2})

    def test_qa_rejects_branch_version_mismatch_and_unsafe_ledger(self) -> None:
        with tempfile.TemporaryDirectory(prefix="build version qa reject ") as temporary:
            repo = GitRepo(Path(temporary) / "repo")
            repo.git("switch", "-c", "release/1.2.1")
            ledger = repo.ledger()
            mismatch = run_cli(
                repo,
                "--stage", "qa",
                "--source-ref", "refs/heads/release/1.2.1",
                "--github-run-id", "1",
                "--github-run-attempt", "1",
                "--rc-ledger", str(ledger),
            )
            self.assertEqual(mismatch.returncode, 2)
            self.assertIn("does not match root package.json", mismatch.stderr)
            self.assertFalse(ledger.exists())

            self.assertEqual(
                build_version.reserve_rc_ordinal(ledger, repo.root, "1.2.0", repo.initial_sha), 1
            )
            ledger.chmod(0o644)
            with self.assertRaisesRegex(build_version.BuildVersionError, "must be user-owned and private"):
                build_version.reserve_rc_ordinal(ledger, repo.root, "1.2.0", "1" * 40)

    def test_production_requires_matching_peeled_tag_and_main_ancestry(self) -> None:
        with tempfile.TemporaryDirectory(prefix="build version production ") as temporary:
            repo = GitRepo(Path(temporary) / "repo", branch="main")
            repo.git("tag", "-a", "v1.2.0", "-m", "release")
            advanced_main_sha = repo.add_commit("main-followup.txt", "later\n", "advance main")
            repo.git("update-ref", "refs/remotes/origin/main", advanced_main_sha)
            repo.git("checkout", "--detach", "refs/tags/v1.2.0")
            result = run_cli(
                repo,
                "--stage", "production",
                "--source-ref", "refs/tags/v1.2.0",
                "--github-run-id", "20",
                "--github-run-attempt", "1",
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            record = json.loads(result.stdout)
            self.assertEqual(record["version"], f"1.2.0+g{repo.initial_sha[:8]}")
            self.assertEqual(record["source"]["sha"], repo.initial_sha)

            repo.git("checkout", "main")
            repo.git("tag", "-a", "v1.2.1", "-m", "version mismatch")
            repo.git("checkout", "--detach", "refs/tags/v1.2.1")
            version_mismatch = run_cli(
                repo,
                "--stage", "production",
                "--source-ref", "refs/tags/v1.2.1",
                "--github-run-id", "21",
                "--github-run-attempt", "1",
            )
            self.assertEqual(version_mismatch.returncode, 2)
            self.assertIn("does not match root package.json", version_mismatch.stderr)

            repo.git("tag", "-d", "v1.2.1")
            repo.git("checkout", "-b", "unreleased", "refs/tags/v1.2.0")
            orphan_sha = repo.add_commit("unreleased.txt", "not on main\n", "unreleased")
            repo.git("update-ref", "refs/heads/main", orphan_sha)
            repo.git("tag", "-a", "v1.2.2", "-m", "not on origin main")
            repo.git("checkout", "--detach", "refs/tags/v1.2.2")
            not_main = run_cli(
                repo,
                "--stage", "production",
                "--source-ref", "refs/tags/v1.2.2",
                "--github-run-id", "22",
                "--github-run-attempt", "1",
            )
            self.assertEqual(not_main.returncode, 2)
            self.assertIn("not contained in fetched main history", not_main.stderr)
            self.assertNotEqual(orphan_sha, repo.initial_sha)

    def test_concurrent_ledger_requests_are_idempotent_and_unique(self) -> None:
        with tempfile.TemporaryDirectory(prefix="build version ledger ") as temporary:
            repo = GitRepo(Path(temporary) / "repo")
            ledger = repo.ledger()
            same_sha_calls = [(str(ledger), str(repo.root), "1.2.0", repo.initial_sha)] * 8
            with ProcessPoolExecutor(max_workers=8) as pool:
                same_ordinals = list(pool.map(reserve_in_worker, same_sha_calls))
            self.assertEqual(same_ordinals, [1] * 8)

            different_shas = [
                repo.initial_sha,
                "1" * 40,
                "2" * 40,
                "3" * 40,
                "4" * 40,
            ]
            calls = [(str(ledger), str(repo.root), "1.2.0", sha) for sha in different_shas]
            with ProcessPoolExecutor(max_workers=5) as pool:
                ordinals = list(pool.map(reserve_in_worker, calls))
            self.assertEqual(sorted(ordinals), [1, 2, 3, 4, 5])
            self.assertEqual(
                build_version.reserve_rc_ordinal(ledger, repo.root, "2.0.0", repo.initial_sha), 1
            )

    def test_github_run_metadata_is_strict_positive_decimal(self) -> None:
        with tempfile.TemporaryDirectory(prefix="build version metadata ") as temporary:
            repo = GitRepo(Path(temporary) / "repo")
            for value in ("0", "01", "+1", "1.0", "１"):
                with self.subTest(value=value):
                    result = run_cli(
                        repo,
                        "--stage", "dev",
                        "--source-ref", "refs/heads/develop",
                        "--github-run-id", value,
                        "--github-run-attempt", "1",
                    )
                    self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()

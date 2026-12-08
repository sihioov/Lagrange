from __future__ import annotations

import json
import os
from importlib.util import find_spec
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

if __package__:
    from . import develop_ci
else:
    import develop_ci

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "scripts/ci/develop_ci.py"


class GitGraph:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.git("init", "-b", "develop")
        self.git("config", "user.name", "Develop CI tests")
        self.git("config", "user.email", "develop-ci@example.invalid")

    def git(self, *args: str) -> str:
        result = subprocess.run(["git", *args], cwd=self.root, text=True, capture_output=True)
        if result.returncode:
            raise AssertionError(result.stderr)
        return result.stdout.strip()

    def write(self, name: str, text: str) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, message: str) -> str:
        self.git("add", "--all")
        self.git("commit", "-m", message)
        return self.git("rev-parse", "HEAD")

    def pr(self, initial: dict[str, str], changes: dict[str, str]) -> dict[str, str]:
        for path, text in initial.items():
            self.write(path, text)
        base = self.commit("base")
        self.git("switch", "-c", "feature")
        for path, text in changes.items():
            self.write(path, text)
        head = self.commit("feature")
        self.git("switch", "develop")
        self.git("merge", "--no-ff", "feature", "-m", "synthetic merge")
        return {"base": base, "head": head, "merge": self.git("rev-parse", "HEAD")}

    def event(self, commits: dict[str, str], *, ref: str = "develop") -> Path:
        path = self.root / "event.json"
        path.write_text(json.dumps({
            "pull_request": {
                "base": {"ref": ref, "sha": commits["base"]},
                "head": {"sha": commits["head"], "repo": {"full_name": "fork/repo"}},
            }
        }), encoding="utf-8")
        return path

    def push_event(
        self, *, before: str, after: str, ref: str, created: bool = False,
        forced: bool = False, deleted: bool = False,
    ) -> Path:
        path = self.root / "push-event.json"
        path.write_text(json.dumps({
            "before": before,
            "after": after,
            "ref": ref,
            "created": created,
            "forced": forced,
            "deleted": deleted,
        }), encoding="utf-8")
        return path


def analyze_pr(root: Path, commits: dict[str, str], event: Path, *, expected: str | None = None):
    return develop_ci.analyze(
        root, event_name="pull_request", event_file=str(event),
        expected_sha=expected or commits["merge"], compare_base="",
    )


class DevelopCiTests(unittest.TestCase):
    def test_narrow_profiles_union_and_full_fallback(self) -> None:
        profiles = (
            ("docs/ROADMAP.md", "docs"),
            ("docs/STATUS.md", "docs"),
            ("docs/agents/domain.md", "docs"),
            ("docs/agents/issue-tracker.md", "docs"),
            ("docs/reviews/new.md", "docs"),
            ("docs/superpowers/plans/2026-10-13-development-efficiency.md", "docs"),
            ("docs/superpowers/plans/2026-12-08-branch-strategy-and-ci.md", "docs"),
            ("apps/web/components/panel.tsx", "web"),
            ("nt/strategies/tests/test_costs.py", "python"),
            ("crates/domain/tests/contract_tests.rs", "rust"),
        )
        for path, expected in profiles:
            with self.subTest(path=path):
                result = develop_ci.classify((develop_ci.Change("M", path),))
                self.assertFalse(result.full)
                self.assertEqual(result.profiles, frozenset({expected}))
        mixed = tuple(develop_ci.Change("M", path) for path, _ in profiles)
        self.assertEqual(develop_ci.classify(mixed).profiles, frozenset({"docs", "web", "python", "rust"}))

        full_paths = (
            "Cargo.lock", "package-lock.json", "nt/uv.lock", ".github/workflows/ci.yml",
            "scripts/ci/develop_ci.py", "deploy/db/validate.sh", "migrations/0069.sql",
            "docs/superpowers/plans/2026-10-23-r4-price-only-simulation-contract-draft.md",
            "docs/superpowers/plans/2026-10-26-r4-baseline-expansion-contract-draft.md",
            "docs/superpowers/plans/2026-10-13-r2-daily-research-beta.md",
            "docs/agents/nested/README.md",
            "docs/contracts/owner-beta-paper-audit-projection-v1.json",
            "docs/decisions/0005-kis-personal-use-entitlement.md",
            "crates/domain/src/lib.rs", "crates/domain/tests/fixtures/valid_contracts.json",
            "crates/auth/tests/krx_schema.rs", "tests/fixtures/build-cache/Cargo.toml",
            "nt/paper-runner/runner.py", "nt/backtest-worker/backtest_worker/__main__.py",
            "apps/web/next.config.mjs", "unknown/README.md",
        )
        for path in full_paths:
            with self.subTest(full_path=path):
                result = develop_ci.classify((develop_ci.Change("M", path),))
                self.assertTrue(result.full)
                self.assertFalse(result.profiles)

    def test_empty_deleted_and_renamed_paths_force_full(self) -> None:
        for changes in (
            (),
            (develop_ci.Change("D", "docs/reviews/old.md"),),
            (develop_ci.Change("R", "docs/reviews/new.md"),),
        ):
            with self.subTest(changes=changes):
                self.assertTrue(develop_ci.classify(changes).full)

    def test_pr_uses_pinned_base_head_and_checks_synthetic_parents(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci graph ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            commits = repo.pr({"docs/ROADMAP.md": "Before.\n"}, {"docs/ROADMAP.md": "After.\n"})
            event = repo.event(commits)
            result = analyze_pr(root, commits, event)
            self.assertEqual(result.profiles, frozenset({"docs"}))
            self.assertEqual(result.changes, (develop_ci.Change("M", "docs/ROADMAP.md"),))
            wrong_parent = json.loads(event.read_text(encoding="utf-8"))
            wrong_parent["pull_request"]["head"]["sha"] = commits["base"]
            event.write_text(json.dumps(wrong_parent), encoding="utf-8")
            with self.assertRaisesRegex(develop_ci.DevelopCiError, "parents"):
                analyze_pr(root, commits, event)
            retargeted = json.loads(event.read_text(encoding="utf-8"))
            retargeted["pull_request"]["head"]["sha"] = commits["head"]
            retargeted["pull_request"]["base"]["ref"] = "main"
            event.write_text(json.dumps(retargeted), encoding="utf-8")
            self.assertTrue(analyze_pr(root, commits, event).full)

    def test_base_rename_of_pr_touched_path_forces_full(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci renamed graph ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            old = "nt/strategies/tests/test_costs.py"
            new = "nt/strategies/tests/test_costs_renamed.py"
            repo.write(old, "value = 1\n")
            repo.commit("common")
            repo.git("switch", "-c", "feature")
            repo.write(old, "value = 2\n")
            head = repo.commit("feature")
            repo.git("switch", "develop")
            repo.git("mv", old, new)
            base = repo.commit("rename on base")
            repo.git("merge", "--no-ff", "feature", "-m", "synthetic merge")
            merge = repo.git("rev-parse", "HEAD")
            commits = {"base": base, "head": head, "merge": merge}
            result = analyze_pr(root, commits, repo.event(commits))
            self.assertTrue(result.full)
            self.assertEqual(result.reason, "merge-paths-differ")

    def test_cli_classifies_synthetic_merge_and_writes_stable_outputs(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci cli graph ") as temp:
            root = Path(temp) / "repo"
            root.mkdir()
            repo = GitGraph(root)
            commits = repo.pr({"docs/ROADMAP.md": "Before.\n"}, {"docs/ROADMAP.md": "After.\n"})
            event = repo.event(commits)
            output = Path(temp) / "github output.txt"
            result = subprocess.run(
                [sys.executable, "-B", str(CLI), "classify", "--event-name", "pull_request",
                 "--event-file", str(event), "--workspace", str(root),
                 "--expected-sha", commits["merge"]],
                cwd=ROOT, env=dict(os.environ, GITHUB_OUTPUT=str(output)),
                text=True, capture_output=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            values = dict(line.split("=", 1) for line in output.read_text(encoding="utf-8").splitlines())
            self.assertEqual(values["full"], "false")
            self.assertEqual(values["baseline_sha"], commits["base"])
            self.assertEqual(values["select_docs"], "true")
            self.assertEqual(values["select_web"], "false")

    def test_manual_fast_requires_safe_base_and_checks_actual_head(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci manual graph ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            repo.write("docs/ROADMAP.md", "Before.\n")
            base = repo.commit("base")
            repo.git("switch", "-c", "topic")
            repo.git("branch", "-D", "develop")
            repo.git("update-ref", "refs/remotes/origin/develop", base)
            repo.write("docs/ROADMAP.md", "After.\n")
            head = repo.commit("topic")
            event = root / "dispatch.json"
            event.write_text("{}", encoding="utf-8")
            result = develop_ci.analyze(
                root, event_name="workflow_dispatch", event_file=str(event),
                expected_sha=head, compare_base="develop",
            )
            self.assertEqual((result.baseline_sha, result.changes), (base, (develop_ci.Change("M", "docs/ROADMAP.md"),)))
            repo.git("update-ref", "refs/remotes/origin/release/0.1", base)
            self.assertEqual(develop_ci.safe_base(root, "release/0.1"), base)
            with self.assertRaisesRegex(develop_ci.DevelopCiError, "comparison ref"):
                develop_ci.safe_base(root, "--help")
            with self.assertRaisesRegex(develop_ci.DevelopCiError, "comparison ref"):
                develop_ci.analyze(
                    root, event_name="workflow_dispatch", event_file=str(event),
                    expected_sha=head, compare_base="",
                )

    def test_unknown_event_and_empty_diff_select_full(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci event ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            repo.write("base.txt", "tracked\n")
            head = repo.commit("base")
            event = root / "event.json"
            event.write_text("{}", encoding="utf-8")
            unknown = develop_ci.analyze(
                root, event_name="push", event_file=str(event), expected_sha=head,
                compare_base="",
            )
            self.assertTrue(unknown.full)
            self.assertTrue(develop_ci.classify(()).full)

    def test_topic_push_uses_actual_fast_forward_range_and_domain_baseline(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci push range ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            repo.write("README.md", "base\n")
            base = repo.commit("base")
            repo.git("switch", "-c", "develop-next")
            repo.write("crates/domain/src/lib.rs", "// develop-only shared change\n")
            repo.commit("develop shared change")
            repo.git("switch", "-c", "fix/release-line", base)
            repo.write("docs/ROADMAP.md", "first pushed fix commit\n")
            before = repo.commit("first fix commit")
            repo.write("docs/ROADMAP.md", "second pushed fix commit\n")
            after = repo.commit("second fix commit")
            event = repo.push_event(
                before=before, after=after, ref="refs/heads/fix/release-line",
            )

            result = develop_ci.analyze(
                root, event_name="push", event_file=str(event), expected_sha=after,
                compare_base="",
            )

            self.assertFalse(result.full)
            self.assertEqual(result.profiles, frozenset({"docs"}))
            self.assertEqual(result.baseline_sha, before)
            self.assertEqual(result.changes, (develop_ci.Change("M", "docs/ROADMAP.md"),))

    def test_develop_push_for_issue_127_docs_change_selects_docs_only(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci issue 127 push ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            plan = "docs/superpowers/plans/2026-12-08-branch-strategy-and-ci.md"
            review = "docs/reviews/2026-12-09-branch-rollout-follow-ups.md"
            repo.write(plan, "Branch rollout plan.\n")
            before = repo.commit("branch rollout baseline")
            repo.write(
                review,
                "# Branch rollout follow-ups\n\n"
                "See the [adopted plan](../superpowers/plans/2026-12-08-branch-strategy-and-ci.md).\n",
            )
            after = repo.commit("docs: defer release verification, protection and deployment follow-ups (#127)")
            event = repo.push_event(before=before, after=after, ref="refs/heads/develop")

            result = develop_ci.analyze(
                root, event_name="push", event_file=str(event), expected_sha=after,
                compare_base="",
            )

            self.assertFalse(result.full)
            self.assertEqual(result.profiles, frozenset({"docs"}))
            self.assertEqual(result.baseline_sha, before)
            self.assertEqual(result.changes, (develop_ci.Change("A", review),))
            repo.git("update-ref", "refs/remotes/origin/develop", after)
            checked = develop_ci.analyze(
                root, event_name="push", event_file=str(event), expected_sha=after,
                compare_base=before,
            )
            self.assertEqual(checked.baseline_sha, before)
            self.assertEqual(checked.changes, result.changes)

    def test_develop_push_mixed_full_range_selects_full_ci(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci mixed push ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            repo.write("README.md", "baseline\n")
            before = repo.commit("develop baseline")
            repo.write("crates/domain/src/lib.rs", "// code added before the final docs commit\n")
            repo.commit("code change")
            repo.write("docs/STATUS.md", "Updated status.\n")
            after = repo.commit("docs status update")
            event = repo.push_event(before=before, after=after, ref="refs/heads/develop")

            result = develop_ci.analyze(
                root, event_name="push", event_file=str(event), expected_sha=after,
                compare_base="",
            )

            self.assertTrue(result.full)
            self.assertEqual(result.reason, "unclassified-path")
            self.assertEqual(result.baseline_sha, before)
            self.assertEqual(
                result.changes,
                (develop_ci.Change("A", "crates/domain/src/lib.rs"), develop_ci.Change("A", "docs/STATUS.md")),
            )

    def test_develop_push_uncertain_deleted_forced_and_non_fast_forward_ranges_select_full(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci uncertain push ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            repo.write("README.md", "baseline\n")
            before = repo.commit("develop baseline")
            repo.write("docs/ROADMAP.md", "Updated.\n")
            after = repo.commit("docs change")
            valid = repo.push_event(before=before, after=after, ref="refs/heads/develop")
            event_data = json.loads(valid.read_text(encoding="utf-8"))
            variants = {
                "forced": {**event_data, "forced": True},
                "deleted": {**event_data, "deleted": True},
                "new branch": {**event_data, "created": True},
                "missing forced flag": {key: value for key, value in event_data.items() if key != "forced"},
                "zero before": {**event_data, "before": "0" * 40},
                "wrong after": {**event_data, "after": before},
                "missing before": {key: value for key, value in event_data.items() if key != "before"},
            }
            repo.git("switch", "-c", "unrelated", before)
            repo.write("unrelated.txt", "unrelated history\n")
            unrelated = repo.commit("unrelated history")
            variants["non-fast-forward"] = {**event_data, "before": unrelated}
            repo.git("switch", "develop")

            for name, fields in variants.items():
                with self.subTest(name=name):
                    valid.write_text(json.dumps(fields), encoding="utf-8")
                    result = develop_ci.analyze(
                        root, event_name="push", event_file=str(valid), expected_sha=after,
                        compare_base="",
                    )
                    self.assertTrue(result.full)
                    self.assertFalse(result.profiles)

    def test_initial_fix_docs_only_requires_unambiguous_develop_origin(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci new fix docs ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            repo.write("README.md", "base\n")
            base = repo.commit("base")
            repo.git("update-ref", "refs/remotes/origin/develop", base)
            repo.git("switch", "-c", "fix/127-docs-only")
            repo.write("docs/ROADMAP.md", "new fix documentation\n")
            after = repo.commit("docs fix")
            event = repo.push_event(
                before="0" * 40, after=after, ref="refs/heads/fix/127-docs-only", created=True,
            )

            result = develop_ci.analyze(
                root, event_name="push", event_file=str(event), expected_sha=after,
                compare_base="",
            )

            self.assertFalse(result.full)
            self.assertEqual(result.profiles, frozenset({"docs"}))
            self.assertEqual(result.baseline_sha, base)

    def test_initial_fix_with_release_ref_or_non_docs_change_selects_full_ci(self) -> None:
        for reason in ("release-ref", "code-change"):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory(prefix="develop ci new fix full ") as temp:
                root = Path(temp)
                repo = GitGraph(root)
                repo.write("README.md", "base\n")
                base = repo.commit("base")
                repo.git("update-ref", "refs/remotes/origin/develop", base)
                if reason == "release-ref":
                    repo.git("update-ref", "refs/remotes/origin/release/1.2.0", base)
                repo.git("switch", "-c", "fix/127-uncertain")
                path = "docs/ROADMAP.md" if reason == "release-ref" else "crates/domain/src/lib.rs"
                repo.write(path, "new change\n")
                after = repo.commit("fix change")
                event = repo.push_event(
                    before="0" * 40, after=after, ref="refs/heads/fix/127-uncertain", created=True,
                )

                result = develop_ci.analyze(
                    root, event_name="push", event_file=str(event), expected_sha=after,
                    compare_base="",
                )

                self.assertTrue(result.full)
                self.assertFalse(result.profiles)

    def test_develop_push_web_and_mixed_profiles_select_full_ci(self) -> None:
        for paths in (
            ("apps/web/components/panel.tsx",),
            ("docs/STATUS.md", "apps/web/components/panel.tsx"),
        ):
            with self.subTest(paths=paths), tempfile.TemporaryDirectory(prefix="develop ci web push ") as temp:
                root = Path(temp)
                repo = GitGraph(root)
                repo.write("README.md", "baseline\n")
                before = repo.commit("develop baseline")
                for path in paths:
                    repo.write(path, "changed\n")
                after = repo.commit("web change")
                event = repo.push_event(before=before, after=after, ref="refs/heads/develop")

                result = develop_ci.analyze(
                    root, event_name="push", event_file=str(event), expected_sha=after,
                    compare_base="",
                )

                self.assertTrue(result.full)
                self.assertEqual(result.reason, "develop-change-not-docs-only")
                self.assertFalse(result.profiles)

    def test_new_feature_and_hotfix_use_their_declared_base(self) -> None:
        for branch, base_ref in (("feature/new-work", "develop"), ("hotfix/urgent", "main")):
            with self.subTest(branch=branch), tempfile.TemporaryDirectory(prefix="develop ci new push ") as temp:
                root = Path(temp)
                repo = GitGraph(root)
                repo.write("README.md", "base\n")
                base = repo.commit("base")
                repo.git("update-ref", f"refs/remotes/origin/{base_ref}", base)
                repo.git("switch", "-c", branch)
                repo.write("docs/ROADMAP.md", "new branch change\n")
                after = repo.commit("branch change")
                repo.git("switch", "-c", f"{base_ref}-advanced", base)
                repo.write("upstream-change.md", "base advanced after the topic cut\n")
                advanced_base = repo.commit("advance declared base")
                repo.git("update-ref", f"refs/remotes/origin/{base_ref}", advanced_base)
                repo.git("switch", branch)
                event = repo.push_event(
                    before="0" * 40, after=after, ref=f"refs/heads/{branch}", created=True,
                )

                result = develop_ci.analyze(
                    root, event_name="push", event_file=str(event), expected_sha=after,
                    compare_base="",
                )

                self.assertFalse(result.full)
                self.assertEqual(result.profiles, frozenset({"docs"}))
                self.assertEqual(result.baseline_sha, base)
                self.assertEqual(result.changes, (develop_ci.Change("A", "docs/ROADMAP.md"),))

    def test_ambiguous_or_forced_topic_creation_falls_back_to_full(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci ambiguous push ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            repo.write("README.md", "base\n")
            base = repo.commit("base")
            repo.git("switch", "-c", "fix/unknown-origin")
            repo.write("docs/ROADMAP.md", "new fix\n")
            after = repo.commit("new fix")
            created = repo.push_event(
                before="0" * 40, after=after, ref="refs/heads/fix/unknown-origin", created=True,
            )
            forced = repo.push_event(
                before=base, after=after, ref="refs/heads/fix/unknown-origin", forced=True,
            )

            for event in (created, forced):
                result = develop_ci.analyze(
                    root, event_name="push", event_file=str(event), expected_sha=after,
                    compare_base="",
                )
                self.assertTrue(result.full)
                self.assertFalse(result.profiles)

    def test_docs_only_topic_push_selects_domain_build_and_test_baseline(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci docs baseline ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            repo.write("README.md", "base\n")
            base = repo.commit("base")
            repo.git("switch", "-c", "feature/docs-only")
            repo.write("docs/ROADMAP.md", "docs only\n")
            after = repo.commit("docs only")
            event = repo.push_event(
                before=base, after=after, ref="refs/heads/feature/docs-only",
            )

            result = develop_ci.analyze(
                root, event_name="push", event_file=str(event), expected_sha=after,
                compare_base="",
            )

            self.assertEqual(result.profiles, frozenset({"docs"}))

    def test_topic_checkers_reuse_the_classifier_baseline_after_remote_base_moves(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci pinned push base ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            repo.write("README.md", "base\n")
            base = repo.commit("base")
            repo.git("update-ref", "refs/remotes/origin/develop", base)
            repo.git("switch", "-c", "feature/docs-only")
            repo.write("docs/ROADMAP.md", "topic docs\n")
            after = repo.commit("docs change")
            event = repo.push_event(
                before="0" * 40, after=after, ref="refs/heads/feature/docs-only", created=True,
            )

            classified = develop_ci.analyze(
                root, event_name="push", event_file=str(event), expected_sha=after,
                compare_base="",
            )
            repo.git("switch", "-c", "develop-advanced", base)
            repo.write("shared-input.toml", "base moved after classification\n")
            advanced = repo.commit("advance develop")
            repo.git("update-ref", "refs/remotes/origin/develop", advanced)
            repo.git("switch", "feature/docs-only")
            event = repo.push_event(
                before="0" * 40, after=after, ref="refs/heads/feature/docs-only", created=True,
            )

            checked = develop_ci.analyze(
                root, event_name="push", event_file=str(event), expected_sha=after,
                compare_base=classified.baseline_sha or "",
            )

            self.assertEqual(classified.baseline_sha, base)
            self.assertEqual(checked.baseline_sha, base)
            self.assertEqual(checked.profiles, frozenset({"docs"}))
            self.assertEqual(checked.changes, (develop_ci.Change("A", "docs/ROADMAP.md"),))

    def test_unknown_and_non_fast_forward_topic_pushes_select_full_ci(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci full push ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            repo.write("README.md", "base\n")
            base = repo.commit("base")
            repo.git("switch", "-c", "feature/unknown-change")
            repo.write("crates/domain/src/lib.rs", "unknown shared path\n")
            after = repo.commit("shared change")
            event = repo.push_event(
                before=base, after=after, ref="refs/heads/feature/unknown-change",
            )
            result = develop_ci.analyze(
                root, event_name="push", event_file=str(event), expected_sha=after,
                compare_base="",
            )
            self.assertTrue(result.full)
            self.assertFalse(result.profiles)

            repo.git("switch", "-c", "feature/diverged", base)
            repo.write("docs/ROADMAP.md", "diverged branch\n")
            diverged = repo.commit("diverged change")
            non_fast_forward_event = repo.push_event(
                before=after, after=diverged, ref="refs/heads/feature/diverged",
            )
            non_fast_forward = develop_ci.analyze(
                root, event_name="push", event_file=str(non_fast_forward_event), expected_sha=diverged,
                compare_base="",
            )
            self.assertTrue(non_fast_forward.full)

    @unittest.skipUnless(find_spec("markdown_it"), "parser tests run in the pinned docs/policy environments")
    def test_docs_check_uses_commonmark_links_and_only_new_destinations(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci docs ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            source = "docs/reviews/guide with spaces.md"
            target = "docs/reviews/target with spaces.md"
            commits = repo.pr(
                {source: "[old broken](missing-old.md)\nBefore.\n",
                 "docs/reviews/diagram with spaces.png": "image"},
                {source: "[old broken](missing-old.md)\nSee [target](<target with spaces.md>).\n"
                 "![image](<diagram with spaces.png>)\n[example](https://example.com)\n"
                 "```md\n[code](missing-in-example.md)\n```\n",
                 target: "Target.\n"},
            )
            event = repo.event(commits)
            result = analyze_pr(root, commits, event)
            develop_ci.check_docs(root, result)

    @unittest.skipUnless(find_spec("markdown_it"), "parser tests run in the pinned docs/policy environments")
    def test_base_only_broken_reference_is_not_new_to_the_pr(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci diverged docs ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            source = "docs/reviews/guide.md"
            repo.write(source, "Intro.\nMiddle.\nTail.\n")
            common = repo.commit("common")
            repo.git("switch", "-c", "feature")
            repo.write(source, "Feature intro.\nMiddle.\nTail.\n")
            head = repo.commit("feature")
            repo.git("switch", "develop")
            repo.write(source, "Intro.\nMiddle.\nTail.\n[base reference](missing-on-base.md)\n")
            base = repo.commit("base update")
            repo.git("merge", "--no-ff", "feature", "-m", "synthetic merge")
            merge = repo.git("rev-parse", "HEAD")
            commits = {"base": base, "head": head, "merge": merge}
            result = analyze_pr(root, commits, repo.event(commits))
            self.assertEqual(result.baseline_sha, base)
            self.assertEqual(result.changes, (develop_ci.Change("M", source),))
            self.assertNotEqual(base, common)
            develop_ci.check_docs(root, result)

    def test_python_syntax_check_rejects_compile_time_errors(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci python ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            path = "nt/strategies/tests/test_costs.py"
            commits = repo.pr({path: "value = 1\n"}, {path: "break\n"})
            result = analyze_pr(root, commits, repo.event(commits))
            with self.assertRaisesRegex(develop_ci.DevelopCiError, "Python syntax check failed"):
                develop_ci.check_python_syntax(root, result)

    @unittest.skipUnless(find_spec("markdown_it"), "parser tests run in the pinned docs/policy environments")
    def test_docs_check_rejects_new_broken_local_reference(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci broken link ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            source = "docs/reviews/guide.md"
            commits = repo.pr({source: "Before.\n"}, {source: "Before.\n[missing](new-missing.md)\n"})
            result = analyze_pr(root, commits, repo.event(commits))
            with self.assertRaisesRegex(develop_ci.DevelopCiError, "does not resolve"):
                develop_ci.check_docs(root, result)

    @unittest.skipUnless(find_spec("markdown_it"), "parser tests run in the pinned docs/policy environments")
    def test_new_human_docs_paths_receive_local_link_validation(self) -> None:
        supported = (
            "docs/STATUS.md",
            "docs/agents/domain.md",
            "docs/superpowers/plans/2026-10-13-development-efficiency.md",
            "docs/superpowers/plans/2026-12-08-branch-strategy-and-ci.md",
        )
        for source in supported:
            with self.subTest(source=source), tempfile.TemporaryDirectory(prefix="develop ci supported docs ") as temp:
                root = Path(temp)
                repo = GitGraph(root)
                commits = repo.pr({source: "Before.\n"}, {source: "Before.\n[missing](new-missing.md)\n"})
                result = analyze_pr(root, commits, repo.event(commits))
                self.assertEqual(result.profiles, frozenset({"docs"}))
                with self.assertRaisesRegex(develop_ci.DevelopCiError, "does not resolve"):
                    develop_ci.check_docs(root, result)

    @unittest.skipUnless(find_spec("markdown_it"), "parser tests run in the pinned docs/policy environments")
    def test_docs_check_rejects_added_markdown_symlink_before_reading(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci markdown symlink ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            repo.write("README.md", "baseline\n")
            before = repo.commit("baseline")
            source = "docs/reviews/guide.md"
            path = root / source
            path.parent.mkdir(parents=True)
            external = root.parent / f"{root.name}-external.md"
            external.write_text("outside repository\n", encoding="utf-8")
            path.symlink_to(external)
            after = repo.commit("add Markdown symlink")
            event = repo.push_event(before=before, after=after, ref="refs/heads/develop")
            result = develop_ci.analyze(
                root, event_name="push", event_file=str(event), expected_sha=after,
                compare_base="",
            )

            self.assertEqual(result.profiles, frozenset({"docs"}))
            with self.assertRaisesRegex(develop_ci.DevelopCiError, "regular file"):
                develop_ci.check_docs(root, result)
            external.unlink()

    def test_markdown_local_target_decodes_encoded_path_before_query(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci encoded link ") as temp:
            root = Path(temp)
            markdown = root / "docs/reviews/guide.md"
            markdown.parent.mkdir(parents=True)
            for name in ("part#one.md", "part?two.md", "path with spaces.md"):
                (markdown.parent / name).touch()
            self.assertEqual(
                develop_ci.local_target(root, markdown, "part%23one.md?mode=example"),
                markdown.parent / "part#one.md",
            )
            self.assertEqual(
                develop_ci.local_target(root, markdown, "part%3Ftwo.md#section"),
                markdown.parent / "part?two.md",
            )
            self.assertEqual(
                develop_ci.local_target(root, markdown, "path%20with%20spaces.md"),
                markdown.parent / "path with spaces.md",
            )

    def test_selected_python_file_missing_from_checkout_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="develop ci missing python ") as temp:
            root = Path(temp)
            repo = GitGraph(root)
            path = "nt/strategies/tests/test_costs.py"
            commits = repo.pr({path: "value = 1\n"}, {path: "value = 2\n"})
            result = analyze_pr(root, commits, repo.event(commits))
            (root / path).unlink()
            with self.assertRaisesRegex(develop_ci.DevelopCiError, "missing from the tested checkout"):
                develop_ci.check_python_syntax(root, result)


class DevelopCiAggregateTests(unittest.TestCase):
    @staticmethod
    def needs(full: bool, selected: tuple[str, ...] = (), **results: str) -> dict:
        picked = set(selected)
        outputs = {"full": str(full).lower()}
        outputs.update({f"select_{name}": str(name in picked).lower() for name in develop_ci.PROFILES})
        jobs = {name: {"result": "skipped"} for name in develop_ci.PROFILES}
        jobs["full-ci"] = {"result": "success" if full else "skipped"}
        jobs.update({name: {"result": result} for name, result in results.items()})
        return {"classify": {"result": "success", "outputs": outputs}, **jobs}

    def test_selected_and_full_results_must_match_exactly(self) -> None:
        self.assertTrue(develop_ci.aggregate(self.needs(False, ("web",), web="success"))[0])
        self.assertTrue(develop_ci.aggregate(self.needs(True))[0])
        for state in ("failure", "cancelled", "skipped"):
            with self.subTest(state=state):
                self.assertFalse(develop_ci.aggregate(self.needs(False, ("web",), web=state))[0])
        self.assertFalse(develop_ci.aggregate(self.needs(False, ("web",), web="success", docs="success"))[0])
        self.assertFalse(develop_ci.aggregate(self.needs(True, **{"full-ci": "skipped"}))[0])
        missing_job = self.needs(False, ("web",), web="success")
        del missing_job["web"]
        self.assertFalse(develop_ci.aggregate(missing_job)[0])
        missing = self.needs(False, ("web",), web="success")
        del missing["classify"]["outputs"]["select_rust"]
        self.assertFalse(develop_ci.aggregate(missing)[0])
        invalid = self.needs(False, ("web",), web="success")
        invalid["classify"]["outputs"]["select_rust"] = "yes"
        self.assertFalse(develop_ci.aggregate(invalid)[0])

    def test_aggregate_keeps_legacy_develop_label_and_allows_topic_label(self) -> None:
        needs = json.dumps(self.needs(False, ("rust",), rust="success"))
        for args, expected in (
            ((), "develop-required: all selected checks succeeded"),
            (("--check-name", "branch-push-required"), "branch-push-required: all selected checks succeeded"),
        ):
            with self.subTest(args=args):
                result = subprocess.run(
                    [sys.executable, "-B", str(CLI), "aggregate", "--needs-json", needs, *args],
                    cwd=ROOT, text=True, capture_output=True, check=False,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), expected)


if __name__ == "__main__":
    unittest.main()

import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from . import pr_route
    from .test_ci_contract import load_workflow
else:
    import pr_route
    from test_ci_contract import load_workflow


class RoutePolicyTests(unittest.TestCase):
    def test_allowed_routes(self):
        cases = (
            ("feature/1-report-filter", "develop", False, "develop"),
            ("fix/2-report-timeout", "develop", False, "develop"),
            ("fix/2-report-timeout", "release/1.2.0", False, "release"),
            ("release/1.2.0", "main", True, "main"),
            ("release/0.0.0", "develop", True, "develop"),
            ("hotfix/3-startup-error", "main", True, "main"),
            ("hotfix/3-startup-error", "develop", True, "develop"),
            ("hotfix/3-startup-error", "release/1.2.0", True, "release"),
            ("develop", "main", True, "main"),
            ("main", "develop", True, "develop"),
        )
        for head, base, same_repo, target in cases:
            with self.subTest(head=head, base=base):
                self.assertEqual(pr_route.check_route(head, base, same_repo=same_repo), target)

    def test_rejected_routes(self):
        cases = (
            ("feature/1-report", "main", True),
            ("feature/1-report", "release/1.2.0", True),
            ("fix/1-report", "main", True),
            ("release/1.2.1", "release/1.2.0", True),
            ("release/1.2.0", "main", False),
            ("release/1.2.0", "develop", False),
            ("hotfix/1-report", "main", False),
            ("hotfix/1-report", "develop", False),
            ("hotfix/1-report", "release/1.2.0", False),
            ("develop", "main", False),
            ("main", "develop", False),
            ("main", "main", True),
            ("develop", "develop", True),
            ("develop", "release/1.2.0", True),
            ("fix/0-report", "develop", True),
            ("fix/01-report", "develop", True),
            ("fix/1-Report", "develop", True),
            ("fix/1-report--filter", "develop", True),
            ("fix/1-report-", "develop", True),
            ("fix/1-report/filter", "develop", True),
            ("release/1.02.0", "main", True),
            ("release/1.2.0-rc.1", "main", True),
            ("release/1.2.0+hash", "main", True),
            ("fix/1-report", "release/1.2", True),
            ("fix/1-report", "release/01.2.0", True),
        )
        for head, base, same_repo in cases:
            with self.subTest(head=head, base=base), self.assertRaises(pr_route.RouteError):
                pr_route.check_route(head, base, same_repo=same_repo)


class PullRequestMergeTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.workspace = self.folder / "checkout"
        self.workspace.mkdir()
        self.git("init", "-q")
        self.empty = self.git("commit-tree", self.git("write-tree"), "-m", "empty base")
        policy = self.workspace / "scripts/ci/pr_route.py"
        policy.parent.mkdir(parents=True)
        policy.write_bytes(Path(pr_route.__file__).read_bytes())
        self.git("add", "scripts/ci/pr_route.py")
        self.base = self.git("commit-tree", self.git("write-tree"), "-p", self.empty, "-m", "base")
        policy.write_text("raise SystemExit(77)\n", encoding="utf-8")
        self.git("add", "scripts/ci/pr_route.py")
        proposed_tree = self.git("write-tree")
        self.head = self.git("commit-tree", proposed_tree, "-p", self.base, "-m", "head")
        self.merge = self.git("commit-tree", proposed_tree, "-p", self.base, "-p", self.head, "-m", "merge")
        self.git("checkout", "--quiet", "--detach", self.merge)
        base_repo = {"id": 10, "full_name": "owner/project"}
        fork_repo = {"id": 11, "full_name": "contributor/project"}
        self.event = {
            "number": 4,
            "action": "opened",
            "repository": base_repo,
            "pull_request": {
                "number": 4,
                "base": {"sha": self.base, "ref": "develop", "repo": base_repo},
                "head": {"sha": self.head, "ref": "feature/12-filter", "repo": fork_repo},
            },
        }
        self.environ = {
            "GITHUB_EVENT_NAME": "pull_request",
            "GITHUB_EVENT_PATH": str(self.folder / "event.json"),
            "GITHUB_WORKSPACE": str(self.workspace),
            "GITHUB_SHA": self.merge,
            "GITHUB_REF": "refs/pull/4/merge",
            "GITHUB_BASE_REF": "develop",
            "GITHUB_HEAD_REF": "feature/12-filter",
            "GITHUB_REPOSITORY": "owner/project",
            "GITHUB_REPOSITORY_ID": "10",
        }

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", *args],
            cwd=self.workspace,
            text=True,
        ).strip()

    def write_event(self):
        Path(self.environ["GITHUB_EVENT_PATH"]).write_text(json.dumps(self.event), encoding="utf-8")

    def run_check(self):
        self.write_event()
        return subprocess.run(
            [sys.executable, "-I", "-B", pr_route.__file__],
            cwd=self.workspace,
            env=os.environ | self.environ,
            text=True,
            capture_output=True,
        )

    def run_workflow_policy_step(self, base_sha):
        self.write_event()
        _, workflow = load_workflow("pr-route.yml")
        step = workflow["jobs"]["policy"]["steps"][2]
        return subprocess.run(
            ["bash", "-c", step["run"]],
            cwd=self.workspace,
            env=os.environ | self.environ | {"POLICY_SHA": base_sha, "RUNNER_TEMP": str(self.folder)},
            text=True,
            capture_output=True,
        )

    def test_accepts_merge_ref_with_exact_parents_and_named_fork(self):
        result = self.run_workflow_policy_step(self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("develop", result.stdout)

    def test_only_an_adopted_target_emits_its_required_check(self):
        _, workflow = load_workflow("pr-route.yml")
        jobs = workflow["jobs"]
        route = jobs["route"]
        self.assertEqual(route["needs"], "policy")
        self.assertEqual(route["if"], "always()")
        self.assertIn("needs.policy.outputs.installed == 'true'", route["name"])
        self.assertIn("|| 'pr-route-installation'", route["name"])
        self.assertEqual(jobs["policy"]["steps"][2]["if"], "steps.base.outputs.installed == 'true'")
        step = jobs["policy"]["steps"][1]
        output = self.folder / "outputs"
        def installed(sha):
            output.write_text("")
            subprocess.run(
                ["bash", "-c", step["run"]], cwd=self.workspace, check=True,
                env=os.environ | {"POLICY_SHA": sha, "GITHUB_OUTPUT": str(output)},
            )
            return output.read_text().strip()
        self.assertEqual(installed(self.base), "installed=false")
        path = self.workspace / ".github/workflows/pr-route.yml"
        path.parent.mkdir(parents=True)
        path.write_text("name: existing workflow")
        self.git("add", ".github/workflows/pr-route.yml")
        adopted = self.git("commit-tree", self.git("write-tree"), "-p", self.base, "-m", "adopt")
        self.assertEqual(installed(adopted), "installed=true")

    def test_workflow_fails_when_base_policy_is_missing(self):
        result = self.run_workflow_policy_step(self.empty)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("scripts/ci/pr_route.py", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_rejects_checkout_when_event_merge_sha_differs(self):
        self.environ["GITHUB_SHA"] = self.head
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("checkout", result.stderr)

    def test_rejects_merge_with_wrong_parent_order(self):
        self.event["pull_request"]["base"]["sha"] = self.head
        self.event["pull_request"]["head"]["sha"] = self.base
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("parents", result.stderr)

    def test_rejects_single_parent_commit(self):
        self.git("checkout", "--quiet", "--detach", self.head)
        self.environ["GITHUB_SHA"] = self.head
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("parents", result.stderr)

    def test_rejects_non_pr_event(self):
        self.environ["GITHUB_EVENT_NAME"] = "push"
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("pull_request", result.stderr)

    def test_rejects_event_with_other_pr_number(self):
        self.environ["GITHUB_REF"] = "refs/pull/5/merge"
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("merge ref", result.stderr)

    def test_rejects_event_with_other_base_repository(self):
        self.event["pull_request"]["base"]["repo"] = {"id": 11, "full_name": "contributor/project"}
        result = self.run_check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("repository", result.stderr)

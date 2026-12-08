import unittest
from unittest.mock import patch

if __package__:
    from . import release_cut as cut
    from .test_ci_contract import SHA_ACTION, action_uses, load_workflow
else:
    import release_cut as cut
    from test_ci_contract import SHA_ACTION, action_uses, load_workflow


class ReleaseCutTests(unittest.TestCase):
    sha = "a" * 40
    ref = "refs/heads/release/1.2.3"
    created = "2026-12-08T01:02:03Z"

    def setUp(self):
        self.event = {"ref": self.ref, "before": cut.ZERO_SHA, "after": self.sha,
                      "created": True, "deleted": False, "forced": False}
        self.release_run = {
            "id": 71, "head_repository": {"full_name": cut.SOURCE}, "head_sha": self.sha,
            "head_branch": "release/1.2.3", "event": "push", "path": cut.RELEASE_WORKFLOW,
            "status": "in_progress", "created_at": self.created,
        }
        self.develop_run = {
            "id": 91, "path": cut.DEVELOP_WORKFLOW,
            "head_repository": {"full_name": cut.SOURCE}, "head_sha": self.sha,
            "head_branch": "develop", "event": "push", "status": "completed",
            "conclusion": "success", "created_at": "2026-12-08T00:58:00Z", "run_attempt": 2,
        }
        self.runs = {"total_count": 1, "workflow_runs": [self.develop_run]}
        self.jobs = {"total_count": 1, "jobs": [
            {"name": "full-ci / required", "head_sha": self.sha,
             "status": "completed", "conclusion": "success"},
        ]}

    def test_resolves_exact_prior_develop_push_after_develop_advanced(self):
        with patch.object(cut, "api", side_effect=[self.release_run, self.runs, self.jobs]) as api:
            evidence = cut.resolve(self.event, self.ref, self.sha, "71")
        self.assertEqual(evidence["release_sha"], self.sha)
        self.assertEqual(evidence["develop_sha"], self.sha)
        self.assertEqual(evidence["develop_run_id"], 91)
        self.assertEqual(evidence["develop_run_attempt"], 2)
        self.assertEqual(evidence["develop_gate"], "full-ci / required")
        self.assertEqual(api.call_args_list[0].args, ("repos/sihioov/Lagrange/actions/runs/71", "--method", "GET"))
        query = api.call_args_list[1].args
        self.assertEqual(query[0], "repos/sihioov/Lagrange/actions/workflows/develop-ci.yml/runs")
        self.assertEqual(query[1:3], ("--method", "GET"))
        self.assertIn("-f", query)
        self.assertIn("created=<=" + self.created, query)
        self.assertIn(f"head_sha={self.sha}", query)
        self.assertTrue(all("--method" in call.args and "GET" in call.args for call in api.call_args_list))

    def test_rejects_non_creation_or_mismatched_push_events_before_api_access(self):
        invalid = (
            self.event | {"created": False}, self.event | {"deleted": True},
            self.event | {"forced": True}, self.event | {"before": "b" * 40},
            self.event | {"after": "b" * 40}, self.event | {"ref": "refs/heads/main"},
            self.event | {"ref": "refs/heads/release/1.2"},
            self.event | {"ref": "refs/heads/release/1.2.3/extra"},
        )
        for event in invalid:
            with self.subTest(event=event), patch.object(cut, "api") as api:
                with self.assertRaises(ValueError):
                    cut.resolve(event, self.ref, self.sha, "71")
                api.assert_not_called()

    def test_source_release_run_must_match_the_run_id_ref_sha_path_event_and_status(self):
        variants = (
            {"head_sha": "b" * 40}, {"head_branch": "develop"}, {"event": "workflow_dispatch"},
            {"path": ".github/workflows/ci.yml"}, {"status": "queued"},
            {"head_repository": {"full_name": "someone/else"}},
        )
        for change in variants:
            with self.subTest(change=change), patch.object(cut, "api", return_value=self.release_run | change):
                with self.assertRaises(ValueError):
                    cut.resolve(self.event, self.ref, self.sha, "71")

    def test_rejects_late_wrong_workflow_pr_and_wrong_sha_candidates(self):
        invalid = (
            self.develop_run | {"created_at": "2026-12-08T01:02:04Z"},
            self.develop_run | {"event": "pull_request"},
            self.develop_run | {"path": ".github/workflows/ci.yml"},
            self.develop_run | {"head_sha": "b" * 40},
            self.develop_run | {"head_branch": "feature/x"},
            self.develop_run | {"head_repository": {"full_name": "someone/else"}},
        )
        for run in invalid:
            with self.subTest(run=run), patch.object(cut, "api", side_effect=[self.release_run,
                    {"total_count": 1, "workflow_runs": [run]}]):
                with self.assertRaisesRegex(ValueError, "No verified develop push"):
                    cut.resolve(self.event, self.ref, self.sha, "71")

    def test_requires_successful_exact_sha_full_ci_gate_and_handles_retained_attempt(self):
        retained = {"total_count": 0, "jobs": []}
        prior_attempt = {"total_count": 1, "jobs": [self.jobs["jobs"][0]]}
        with patch.object(cut, "api", side_effect=[self.release_run, self.runs, retained,
                prior_attempt]) as api:
            evidence = cut.resolve(self.event, self.ref, self.sha, "71")
        self.assertEqual(evidence["develop_run_attempt"], 1)
        self.assertIn("/attempts/2/jobs", api.call_args_list[2].args[0])
        self.assertIn("/attempts/1/jobs", api.call_args_list[3].args[0])

        for job in (self.jobs["jobs"][0] | {"head_sha": "b" * 40},
                    self.jobs["jobs"][0] | {"conclusion": "failure"},
                    self.jobs["jobs"][0] | {"status": "in_progress"},
                    self.jobs["jobs"][0] | {"name": "required"},
                    self.jobs["jobs"][0] | {"name": "full-ci"}):
            page = {"total_count": 1, "jobs": [job]}
            with self.subTest(job=job), patch.object(cut, "api", side_effect=[self.release_run,
                    self.runs, page, page]):
                with self.assertRaisesRegex(ValueError, "No verified develop push"):
                    cut.resolve(self.event, self.ref, self.sha, "71")

    def test_no_candidate_has_short_retry_instructions(self):
        with patch.object(cut, "api", side_effect=[self.release_run, {"total_count": 0, "workflow_runs": []}]):
            with self.assertRaisesRegex(ValueError, "Rerun after its CI succeeds only if that push predates this release"):
                cut.resolve(self.event, self.ref, self.sha, "71")

    def test_real_workflow_is_creation_only_read_only_and_retry_isolated(self):
        _, workflow = load_workflow("release-cut.yml")
        self.assertEqual(set(workflow["on"]), {"push"})
        self.assertEqual(workflow["on"]["push"]["branches"], ["release/**"])
        self.assertEqual(workflow["permissions"], {})
        self.assertEqual(workflow["concurrency"], {
            "group": "release-cut-${{ github.run_id }}-${{ github.run_attempt }}",
            "cancel-in-progress": "false",
        })
        job = workflow["jobs"]["verify"]
        for guard in ("github.event.deleted != true", "github.event.created == true",
                      "github.event.forced != true", "github.event.before == '" + cut.ZERO_SHA + "'",
                      "github.event.after != '" + cut.ZERO_SHA + "'"):
            self.assertIn(guard, job["if"])
        self.assertEqual(job["permissions"], {"actions": "read", "contents": "read"})
        checkout = job["steps"][0]
        self.assertRegex(checkout["uses"], SHA_ACTION)
        self.assertEqual(checkout["with"], {
            "ref": "${{ github.sha }}", "fetch-depth": "1", "persist-credentials": "false",
        })
        self.assertEqual(action_uses(workflow), [checkout["uses"]])
        verify = job["steps"][1]
        self.assertEqual(verify["env"], {"GH_TOKEN": "${{ github.token }}"})
        self.assertIn("release_cut.py", verify["run"])
        self.assertIn("$GITHUB_SHA", verify["run"])
        self.assertIn("$GITHUB_REF", verify["run"])
        self.assertIn("$GITHUB_RUN_ID", verify["run"])
        self.assertIn("$GITHUB_EVENT_PATH", verify["run"])
        self.assertNotIn("secrets", workflow)
        self.assertNotIn("environment", job)


if __name__ == "__main__":
    unittest.main()

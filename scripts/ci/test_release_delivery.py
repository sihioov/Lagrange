from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

# unittest imports this file as a package module; pytest also collects it directly.
if __package__:
    from . import release_delivery as delivery
    from .test_ci_contract import SHA_ACTION, action_uses, load_workflow
else:
    import release_delivery as delivery
    from test_ci_contract import SHA_ACTION, action_uses, load_workflow


class ReleaseDeliveryTests(unittest.TestCase):
    commit = "a" * 40

    def setUp(self):
        self.run_info = {
            "head_repository": {"full_name": delivery.SOURCE}, "head_sha": self.commit,
            "head_branch": "main", "event": "push", "path": ".github/workflows/ci.yml",
            "status": "completed", "conclusion": "success", "run_attempt": 2,
        }
        self.jobs = {"total_count": 2, "jobs": [
            {"name": "paper-image-integration", "status": "completed", "conclusion": "skipped",
             "head_sha": self.commit},
            {"name": "required", "status": "completed", "conclusion": "success",
             "head_sha": self.commit},
        ]}

    def test_requires_exact_ci_and_successful_jobs_in_current_attempt(self):
        with patch.object(delivery, "api", side_effect=[self.run_info, self.jobs]) as api:
            self.assertEqual(delivery.check_ci(self.commit, "123"), 2)
            self.assertIn("/attempts/2/jobs", api.call_args.args[0])
        # A rerun retains the earlier attempt's required pass when another job was retried.
        with patch.object(delivery, "api", side_effect=[self.run_info,
                {"total_count": 1, "jobs": self.jobs["jobs"][:1]}, self.jobs]):
            self.assertEqual(delivery.check_ci(self.commit, "123"), 2)
        for key, value in (("head_sha", "b" * 40), ("head_branch", "feature"),
                           ("event", "pull_request"), ("path", "other.yml"),
                           ("head_repository", {"full_name": "other/repo"})):
            with self.subTest(key=key), patch.object(delivery, "api", return_value=self.run_info | {key: value}):
                with self.assertRaises(ValueError):
                    delivery.check_ci(self.commit, "123")
        for conclusion in ("skipped", "failure", "cancelled"):
            altered_jobs = {"total_count": 2, "jobs": [
                self.jobs["jobs"][0],
                self.jobs["jobs"][1] | {"conclusion": conclusion},
            ]}
            with self.subTest(conclusion=conclusion), \
                    patch.object(delivery, "api", side_effect=[self.run_info, altered_jobs]):
                with self.assertRaises(ValueError):
                    delivery.check_ci(self.commit, "123")

    def test_tag_push_requires_a_new_unforced_ref_and_matching_tag_checkout(self):
        tag_ref = "refs/tags/v1.2.3"
        tag_object = "b" * 40
        event = {
            "ref": tag_ref, "before": delivery.ZERO_SHA, "after": tag_object,
            "created": True, "deleted": False, "forced": False,
        }
        # Annotated tag pushes may report either the tag object or its peeled commit.
        self.assertEqual(delivery.verify_tag_push(event, tag_ref, self.commit, tag_object,
                                                  self.commit, self.commit), {
            "ref": tag_ref, "tag_object": tag_object,
            "peeled_commit": self.commit, "checkout_sha": self.commit,
        })
        delivery.verify_tag_push(event | {"after": self.commit}, tag_ref, self.commit,
                                 tag_object, self.commit, self.commit)
        # A lightweight tag has the same object and peeled commit SHA.
        delivery.verify_tag_push(event | {"after": self.commit}, tag_ref, self.commit,
                                 self.commit, self.commit, self.commit)

        altered = (
            (event | {"ref": "refs/tags/v1.2.2"}, tag_ref, self.commit, tag_object, self.commit, self.commit),
            (event | {"before": "c" * 40}, tag_ref, self.commit, tag_object, self.commit, self.commit),
            (event | {"created": False}, tag_ref, self.commit, tag_object, self.commit, self.commit),
            (event | {"deleted": True}, tag_ref, self.commit, tag_object, self.commit, self.commit),
            (event | {"forced": True}, tag_ref, self.commit, tag_object, self.commit, self.commit),
            (event | {"after": "d" * 40}, tag_ref, self.commit, tag_object, self.commit, self.commit),
            (event, "refs/tags/v1.2.2", self.commit, tag_object, self.commit, self.commit),
            (event, tag_ref, "e" * 40, tag_object, self.commit, self.commit),
            (event, tag_ref, self.commit, tag_object, self.commit, "f" * 40),
            (event, tag_ref, self.commit, tag_object, "d" * 40, self.commit),
        )
        for values in altered:
            with self.subTest(event=values[0], ref=values[1]):
                with self.assertRaises(ValueError):
                    delivery.verify_tag_push(*values)

    def test_check_tag_push_peels_real_annotated_and_lightweight_refs(self):
        with tempfile.TemporaryDirectory() as temporary:
            repository = Path(temporary) / "repository"
            repository.mkdir()

            def git(*args):
                result = subprocess.run(
                    ["git", *args], cwd=repository, text=True, capture_output=True, check=False
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                return result.stdout.strip()

            git("init", "-q", "-b", "main")
            git("config", "user.name", "Tag Validation Tests")
            git("config", "user.email", "tag-validation@example.invalid")
            (repository / "fixture.txt").write_text("fixture\n", encoding="utf-8")
            git("add", "fixture.txt")
            git("commit", "-qm", "fixture commit")
            commit = git("rev-parse", "HEAD")
            tag_ref = "refs/tags/v1.2.3"
            event_path = repository / "event.json"
            real_check_output = subprocess.check_output

            def check_output_in_repository(command, **kwargs):
                return real_check_output(command, cwd=repository, **kwargs)

            with patch.object(delivery.subprocess, "check_output", side_effect=check_output_in_repository):
                git("tag", "-a", "v1.2.3", "-m", "annotated fixture")
                tag_object = git("rev-parse", tag_ref)
                event_path.write_text(json.dumps({
                    "ref": tag_ref, "before": delivery.ZERO_SHA, "after": tag_object,
                    "created": True, "deleted": False, "forced": False,
                }), encoding="utf-8")
                annotated = delivery.check_tag_push(event_path, tag_ref, commit)
                self.assertEqual(annotated, {
                    "ref": tag_ref, "tag_object": tag_object, "peeled_commit": commit,
                    "checkout_sha": commit, "object_type": "tag",
                })

                git("tag", "v1.2.4")
                lightweight_ref = "refs/tags/v1.2.4"
                event_path.write_text(json.dumps({
                    "ref": lightweight_ref, "before": delivery.ZERO_SHA, "after": commit,
                    "created": True, "deleted": False, "forced": False,
                }), encoding="utf-8")
                lightweight = delivery.check_tag_push(event_path, lightweight_ref, commit)
                self.assertEqual(lightweight, {
                    "ref": lightweight_ref, "tag_object": commit, "peeled_commit": commit,
                    "checkout_sha": commit, "object_type": "commit",
                })

    def test_resolves_tag_sha_ci_when_main_has_advanced_and_checks_required_gate(self):
        # A newer main tip does not replace the tag commit's exact CI evidence.
        rows = {"total_count": 4, "workflow_runs": [
            {"id": 10, "path": delivery.CI_WORKFLOW, "head_repository": {"full_name": delivery.SOURCE},
             "head_sha": "b" * 40, "head_branch": "main", "event": "push",
             "status": "completed", "conclusion": "success"},
            {"id": 11, "path": delivery.CI_WORKFLOW, "head_repository": {"full_name": delivery.SOURCE},
             "head_sha": self.commit, "head_branch": "feature", "event": "push",
             "status": "completed", "conclusion": "success"},
            {"id": 12, "path": ".github/workflows/develop-ci.yml",
             "head_repository": {"full_name": delivery.SOURCE}, "head_sha": self.commit,
             "head_branch": "main", "event": "push", "status": "completed", "conclusion": "success"},
            {"id": 13, "path": delivery.CI_WORKFLOW, "head_repository": {"full_name": delivery.SOURCE},
             "head_sha": self.commit, "head_branch": "main", "event": "push",
             "status": "completed", "conclusion": "success"},
        ]}
        with patch.object(delivery, "api", side_effect=[rows, self.run_info, self.jobs]) as api:
            evidence = delivery.resolve_main_ci(self.commit)
        self.assertEqual(evidence, {"run_id": 13, "attempt": 2, "sha": self.commit})
        self.assertEqual(api.call_args_list[0].args, (
            f"repos/{delivery.SOURCE}/actions/workflows/ci.yml/runs",
            "--method", "GET", "-f", f"head_sha={self.commit}", "-f", "branch=main", "-f", "status=completed",
            "-f", "per_page=100",
        ))
        self.assertIn("/runs/13/attempts/2/jobs", api.call_args_list[-1].args[0])

    def test_main_ci_resolution_fails_for_missing_runs_wrong_sha_or_missing_required_job(self):
        with patch.object(delivery, "api", return_value={"total_count": 0, "workflow_runs": []}):
            with self.assertRaisesRegex(ValueError, "no successful main CI run"):
                delivery.resolve_main_ci(self.commit)

        candidate = {"total_count": 1, "workflow_runs": [{
            "id": 19, "path": delivery.CI_WORKFLOW, "head_repository": {"full_name": delivery.SOURCE},
            "head_sha": self.commit, "head_branch": "main", "event": "push",
            "status": "completed", "conclusion": "success",
        }]}
        with patch.object(delivery, "api", side_effect=[candidate, self.run_info | {"head_sha": "b" * 40}]):
            with self.assertRaisesRegex(ValueError, "no successful main CI run"):
                delivery.resolve_main_ci(self.commit)

        missing_required = {"total_count": 1, "jobs": [self.jobs["jobs"][0]]}
        with patch.object(delivery, "api", side_effect=[candidate, self.run_info,
                missing_required, missing_required]):
            with self.assertRaisesRegex(ValueError, "no successful main CI run"):
                delivery.resolve_main_ci(self.commit)

        wrong_job_sha = {"total_count": 2, "jobs": [
            self.jobs["jobs"][0], self.jobs["jobs"][1] | {"head_sha": "b" * 40},
        ]}
        with patch.object(delivery, "api", side_effect=[candidate, self.run_info, wrong_job_sha]):
            with self.assertRaisesRegex(ValueError, "no successful main CI run"):
                delivery.resolve_main_ci(self.commit)

    def test_tag_ci_workflow_is_creation_push_only_read_only_and_calls_existing_ci(self):
        _, workflow = load_workflow("release-tag-ci.yml")
        self.assertEqual(set(workflow["on"]), {"push"})
        self.assertEqual(workflow["on"]["push"], {"tags": ["v*"]})
        self.assertEqual(workflow["permissions"], {})
        verify = workflow["jobs"]["verify-tag"]
        self.assertIn("github.event.deleted != true", verify["if"])
        self.assertIn("github.event.after != '0000000000000000000000000000000000000000'", verify["if"])
        self.assertEqual(verify["permissions"], {"actions": "read", "contents": "read"})
        self.assertNotIn("environment", verify)
        self.assertEqual(verify["steps"][0]["uses"].split("@")[0], "actions/checkout")
        for use in action_uses(workflow):
            self.assertRegex(use, SHA_ACTION)
        checkout = verify["steps"][0]["with"]
        self.assertEqual(checkout["ref"], "${{ github.sha }}")
        self.assertEqual(checkout["fetch-depth"], "0")
        self.assertEqual(checkout["persist-credentials"], "false")
        commands = "\n".join(step.get("run", "") for step in verify["steps"])
        self.assertIn("check-tag-push", commands)
        self.assertIn("--stage production --source-ref \"$GITHUB_REF\"", commands)
        self.assertIn("--github-run-id \"$GITHUB_RUN_ID\"", commands)
        self.assertIn("--github-run-attempt \"$GITHUB_RUN_ATTEMPT\"", commands)
        self.assertIn("resolve-main-ci", commands)
        self.assertIn("GITHUB_STEP_SUMMARY", commands)
        self.assertIn("$tag.object_type", commands)
        self.assertIn("$tag.peeled_commit == $sha and $ci.sha == $sha", commands)
        self.assertLess(commands.index("check-tag-push"), commands.index("--stage production"))
        self.assertLess(commands.index("--stage production"), commands.index("resolve-main-ci"))
        self.assertTrue(any(step.get("env", {}).get("GH_TOKEN") == "${{ github.token }}"
                            for step in verify["steps"]))
        call = workflow["jobs"]["ci"]
        self.assertEqual(call["needs"], "verify-tag")
        self.assertEqual(call["uses"], "./.github/workflows/ci.yml")
        self.assertEqual(call["permissions"], {"contents": "read"})
        self.assertNotIn("secrets", call)
        self.assertNotIn("environment", call)
        self.assertEqual(action_uses(workflow), [verify["steps"][0]["uses"]])
        self.assertEqual(set(verify["permissions"].values()), {"read"})
        self.assertNotIn("secrets", workflow)
        self.assertNotIn("environment", workflow)

    def test_release_push_and_release_pr_runs_are_not_deployment_candidates(self):
        for event, branch in (("push", "release/1.2"),
                               ("pull_request", "release/1.2")):
            run_info = self.run_info | {"event": event, "head_branch": branch}
            with self.subTest(event=event, branch=branch), \
                    patch.object(delivery, "api", return_value=run_info) as api:
                with self.assertRaises(ValueError):
                    delivery.check_ci(self.commit, "123")
                api.assert_called_once()

    def test_delivery_workflow_is_main_dispatch_only(self):
        _, workflow = load_workflow("release-delivery.yml")
        self.assertEqual(set(workflow["on"]), {"workflow_dispatch"})
        self.assertEqual(workflow["permissions"], {})
        job = workflow["jobs"]["delivery"]
        self.assertEqual(job["if"], "github.repository == 'sihioov/Lagrange' && github.ref == 'refs/heads/main'")
        self.assertEqual(job["environment"], "release-delivery")
        self.assertEqual(job["runs-on"], "ubuntu-24.04")
        actions = action_uses(workflow)
        self.assertEqual([use.split("@")[0] for use in actions],
                         ["actions/checkout", "actions/attest-build-provenance"])
        for use in actions:
            self.assertRegex(use, SHA_ACTION)
        self.assertEqual(job["steps"][0]["with"]["persist-credentials"], "false")

    @unittest.skipUnless(shutil.which("jq"), "the workflow's Docker store check requires jq")
    def test_docker_store_check_requires_the_containerd_driver_status_row(self):
        _, workflow = load_workflow("release-delivery.yml")
        prefix = "docker info --format '{{json .DriverStatus}}' | "
        (probe,) = [line.removeprefix(prefix) for step in workflow["jobs"]["delivery"]["steps"]
                    for line in step.get("run", "").splitlines() if line.startswith(prefix)]
        command = shlex.split(probe)
        self.assertEqual(command[:2], ["jq", "-e"])
        row = ["driver-type", "io.containerd.snapshotter.v1"]
        for status, accepted in (([row], True), ([["Backing Filesystem", "extfs"], row], True),
                                 ([], False), (None, False), (row, False),
                                 ([["other", row[1]], [row[0], "overlay2"]], False)):
            with self.subTest(status=status):
                result = subprocess.run(command, input=json.dumps(status), text=True, capture_output=True)
                self.assertEqual(result.returncode == 0, accepted, result.stderr)

    def test_public_or_mutable_store_rejected_before_upload(self):
        for private, enabled in ((False, True), (True, False)):
            repository = {"full_name": "test/store", "private": private,
                          "visibility": "private" if private else "public"}
            with patch.object(delivery, "api", side_effect=[repository, {"enabled": enabled}]):
                with self.assertRaises(ValueError):
                    delivery.private_store("test/store", writing=True)

    def test_publish_requires_matching_remote_digests_before_finalizing(self):
        names = {"release-bundle.json", "release.manifest", "d8-artifact.json",
                 "d8-COMPLETE", "images.tar.zst.part000000", *delivery.RESERVED}
        hashes = {name: "sha256:" + "a" * 64 for name in names}
        tag = delivery.release_tag(self.commit, 8, 1)
        assets = [{"name": name, "state": "uploaded", "digest": digest} for name, digest in hashes.items()]
        draft = {"tag_name": tag, "draft": True, "assets": assets}
        published = dict(draft, draft=False, immutable=True)
        with patch.object(delivery, "private_store"), patch.object(delivery, "inventory", return_value=hashes), \
                patch.object(delivery, "verify_record"), patch.object(delivery.subprocess, "run"):
            with patch.object(delivery, "api", side_effect=[{"id": 42}, draft, published]) as api:
                with redirect_stdout(io.StringIO()):
                    delivery.publish("test/store", Path("files"), self.commit, tag)
                self.assertIn("draft=false", api.call_args.args)
            assets[0]["digest"] = "sha256:" + "b" * 64
            with patch.object(delivery, "api", side_effect=[{"id": 42}, draft]) as api:
                with self.assertRaisesRegex(ValueError, "exact verified assets"):
                    delivery.publish("test/store", Path("files"), self.commit, tag)
                self.assertEqual(api.call_count, 2)

    def test_fetch_verifies_release_and_source_before_exposing_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "assets"
            store.mkdir()
            chunk = "images.tar.zst.part000000"
            for name in ("release-bundle.json", "release.manifest", "d8-artifact.json", "d8-COMPLETE", chunk):
                (store / name).write_bytes(name.encode())
            tag = delivery.release_tag(self.commit, 8, 1)
            with patch.object(delivery, "check_ci", return_value=2):
                delivery.write_record(store, self.commit, 4, 8, 1)
            self.assertEqual(json.loads((store / delivery.RECORD).read_text())["ci_attempt"], 2)
            (store / delivery.SIGNATURE).write_bytes(b"signature fixture")
            release = {"immutable": True, "draft": False, "tag_name": tag, "assets": [
                {"name": key, "digest": value, "state": "uploaded"}
                for key, value in delivery.inventory(store).items()
            ]}
            output = Path(tmp) / "received"

            def gh(command, **kwargs):
                if command[1:3] == ["release", "download"]:
                    for file in store.iterdir():
                        (Path(command[-1]) / file.name).write_bytes(file.read_bytes())
                else:
                    self.assertEqual(command[1:3], ["attestation", "verify"])
                    self.assertIn("--deny-self-hosted-runners", command)
                    self.assertEqual(command[command.index("--source-digest") + 1], self.commit)
                    return delivery.SOURCE_REPOSITORY_ID + "\n"

            with patch.object(delivery, "private_store"), patch.object(delivery, "api", return_value=release), \
                    patch.object(delivery.subprocess, "run", side_effect=gh), \
                    patch.object(delivery.subprocess, "check_output", side_effect=gh):
                delivery.fetch("test/store", output, self.commit, tag)
                self.assertEqual(set(delivery.inventory(output / "bundle")), set(delivery.inventory(store)) - delivery.RESERVED)
                (store / chunk).write_bytes(b"corrupt")
                rejected = Path(tmp) / "corrupt"
                with self.assertRaisesRegex(ValueError, "digest mismatch"):
                    delivery.fetch("test/store", rejected, self.commit, tag)
                self.assertFalse(rejected.exists())
                # Even if the storage service reports the altered bytes, the signed inventory binds them.
                altered = next(asset for asset in release["assets"] if asset["name"] == chunk)
                altered["digest"] = delivery.inventory(store)[chunk]
                with self.assertRaisesRegex(ValueError, "authenticated build inventory"):
                    delivery.fetch("test/store", rejected, self.commit, tag)
                self.assertFalse(rejected.exists())


if __name__ == "__main__":
    unittest.main()

import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

if __package__:
    from . import paper_image_build_evidence
else:
    import paper_image_build_evidence


class PaperImageBuildMetadataTests(unittest.TestCase):
    SHA = "a" * 40
    RUN_ID = 12345
    ATTEMPT = 2

    def inputs(self):
        sha = self.SHA
        build_version = {
            "schema_version": 1,
            "version": "1.2.3-dev+g" + sha[:8],
            "stage": "dev",
            "source": {"ref": "refs/heads/develop", "sha": sha},
            "github": {"run_id": self.RUN_ID, "run_attempt": self.ATTEMPT},
            "qa": None,
        }
        evidence = {
            "format": "lagrange-paper-fixture-image-checks-v1",
            "source_commit": sha,
            "services": [
                {"service": name, "image_id": "sha256:" + f"{index + 1:064x}", "revision": sha}
                for index, name in enumerate(paper_image_build_evidence.SERVICES)
            ],
        }
        evidence_bytes = (json.dumps(evidence, sort_keys=True, separators=(",", ":")) + "\n").encode()
        return build_version, evidence, evidence_bytes

    def create(self, build_version, paper_evidence, evidence_bytes, *, expected_sha=None):
        return paper_image_build_evidence.create_metadata(
            build_version, paper_evidence, evidence_bytes,
            expected_sha=expected_sha or self.SHA,
            expected_run_id=self.RUN_ID,
            expected_run_attempt=self.ATTEMPT,
        )

    def test_build_metadata_refuses_sha_revision_digest_and_count_drift(self):
        build, evidence, raw = self.inputs()
        with self.assertRaises(paper_image_build_evidence.EvidenceError):
            self.create(build, evidence, raw, expected_sha="d" * 40)

        bad_build = copy.deepcopy(build)
        bad_build["source"]["sha"] = "d" * 40
        with self.assertRaises(paper_image_build_evidence.EvidenceError):
            self.create(bad_build, evidence, raw)

        bad_revision = copy.deepcopy(evidence)
        bad_revision["services"][0]["revision"] = "d" * 40
        with self.assertRaises(paper_image_build_evidence.EvidenceError):
            self.create(build, bad_revision, raw)

        bad_image_digest = copy.deepcopy(evidence)
        bad_image_digest["services"][0]["image_id"] = "sha256:" + "not-a-digest"
        with self.assertRaises(paper_image_build_evidence.EvidenceError):
            self.create(build, bad_image_digest, raw)

        bad_count = copy.deepcopy(evidence)
        bad_count["services"].pop()
        with self.assertRaises(paper_image_build_evidence.EvidenceError):
            self.create(build, bad_count, raw)

    def test_cli_writes_only_metadata_and_reports_uploaded_file_digest(self):
        build, evidence, raw = self.inputs()
        with tempfile.TemporaryDirectory(prefix="paper-build-evidence-") as temporary:
            root = Path(temporary)
            build_path = root / "build-version.json"
            evidence_path = root / "paper-image-evidence.json"
            output_path = root / "paper-image-dev-build-evidence.json"
            github_output_path = root / "github-output"
            build_path.write_text(json.dumps(build), encoding="utf-8")
            evidence_path.write_bytes(raw)
            github_output_path.write_text("", encoding="utf-8")
            result = subprocess.run([
                sys.executable,
                paper_image_build_evidence.__file__,
                "--build-version", str(build_path),
                "--paper-evidence", str(evidence_path),
                "--expected-sha", self.SHA,
                "--expected-run-id", str(self.RUN_ID),
                "--expected-run-attempt", str(self.ATTEMPT),
                "--output", str(output_path),
                "--github-output", str(github_output_path),
            ], capture_output=True, text=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "")
            raw = output_path.read_bytes()
            metadata = json.loads(raw)
            outputs = dict(line.split("=", 1) for line in github_output_path.read_text().splitlines())
            self.assertEqual(metadata["source_sha"], self.SHA)
            self.assertEqual(metadata["version"], build["version"])
            self.assertEqual(metadata["github_run_id"], self.RUN_ID)
            self.assertEqual(metadata["github_run_attempt"], self.ATTEMPT)
            self.assertEqual([row["service"] for row in metadata["services"]],
                             sorted(paper_image_build_evidence.SERVICES))
            self.assertEqual(metadata["paper_image_evidence_sha256"], hashlib.sha256(evidence_path.read_bytes()).hexdigest())
            self.assertEqual(set(metadata), {
                "format", "version", "stage", "source_ref", "source_sha",
                "github_run_id", "github_run_attempt", "paper_image_evidence_sha256", "services",
            })
            self.assertEqual(outputs["artifact_sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual(outputs["source_sha"], self.SHA)
            self.assertEqual(outputs["version"], build["version"])
            self.assertEqual(outputs["evidence_sha256"], hashlib.sha256(evidence_path.read_bytes()).hexdigest())
            self.assertNotIn("producer_receipt_evidence", metadata)

#!/usr/bin/env python3
"""Bind sanitized Paper image metadata to one development build version."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any


SHA_RE = re.compile(r"[0-9a-f]{40}\Z")
IMAGE_RE = re.compile(r"sha256:[0-9a-f]{64}\Z")
SERVICES = (
    "db-role-bootstrap", "db-migrate", "api-server", "web", "research-worker",
    "recommendation-runner", "candidate-runner", "owner-beta-runner",
    "owner-equity-v2-runner", "nt-backtest-worker-1", "nt-backtest-worker-2",
    "paper-scheduler", "owner-beta-simulation-runner",
)


class EvidenceError(ValueError):
    """A build identity or Paper image projection is invalid."""


def _need(condition: bool, message: str) -> None:
    if not condition:
        raise EvidenceError(message)


def _positive(value: Any, name: str) -> int:
    _need(type(value) is int and value > 0, f"{name} is invalid")
    return value


def create_metadata(build: Any, evidence: Any, evidence_bytes: bytes, *,
                    expected_sha: str, expected_run_id: int,
                    expected_run_attempt: int) -> dict[str, Any]:
    _need(bool(SHA_RE.fullmatch(expected_sha)), "workflow SHA is invalid")
    _need(isinstance(build, dict), "build version is invalid")
    _need(type(build.get("schema_version")) is int and build["schema_version"] == 1
          and build.get("stage") == "dev" and build.get("qa") is None,
          "build version stage is invalid")
    source, run = build.get("source"), build.get("github")
    _need(isinstance(source, dict) and isinstance(run, dict), "build identity is invalid")
    sha = source.get("sha")
    _need(source.get("ref") == "refs/heads/develop" and sha == expected_sha
          and isinstance(sha, str) and bool(SHA_RE.fullmatch(sha)),
          "build source does not match develop workflow SHA")
    version = build.get("version")
    _need(isinstance(version, str) and version and "\n" not in version and "\r" not in version,
          "build version string is invalid")
    run_id = _positive(run.get("run_id"), "GitHub run ID")
    attempt = _positive(run.get("run_attempt"), "GitHub run attempt")
    _need(run_id == expected_run_id and attempt == expected_run_attempt,
          "build version run identity does not match workflow")

    _need(isinstance(evidence, dict) and evidence.get("source_commit") == sha,
          "Paper evidence source SHA does not match the build")
    rows = evidence.get("services")
    _need(isinstance(rows, list) and len(rows) == len(SERVICES),
          "Paper image service count is invalid")
    services: dict[str, dict[str, str]] = {}
    for row in rows:
        _need(isinstance(row, dict) and set(row) == {"service", "image_id", "revision"},
              "Paper image service shape is invalid")
        name, image_id, revision = row["service"], row["image_id"], row["revision"]
        _need(isinstance(name, str) and name in SERVICES and name not in services,
              "Paper image service name is invalid or duplicated")
        _need(isinstance(image_id, str) and bool(IMAGE_RE.fullmatch(image_id)),
              "Paper image digest is invalid")
        _need(revision == sha, "Paper image revision does not match the build")
        services[name] = {"service": name, "image_id": image_id, "revision": revision}
    _need(set(services) == set(SERVICES), "Paper image service set is incomplete")

    return {
        "format": "lagrange-paper-image-dev-build-evidence-v1",
        "version": version,
        "stage": "dev",
        "source_ref": source["ref"],
        "source_sha": sha,
        "github_run_id": run_id,
        "github_run_attempt": attempt,
        "paper_image_evidence_sha256": hashlib.sha256(evidence_bytes).hexdigest(),
        "services": [services[name] for name in sorted(services)],
    }


def positive_decimal(value: str) -> int:
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise argparse.ArgumentTypeError("must be a positive decimal integer")
    return int(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build-version", required=True, type=Path)
    parser.add_argument("--paper-evidence", required=True, type=Path)
    parser.add_argument("--expected-sha", required=True)
    parser.add_argument("--expected-run-id", required=True, type=positive_decimal)
    parser.add_argument("--expected-run-attempt", required=True, type=positive_decimal)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--github-output", type=Path)
    args = parser.parse_args(argv)
    try:
        build = json.loads(args.build_version.read_text(encoding="utf-8"))
        evidence_bytes = args.paper_evidence.read_bytes()
        evidence = json.loads(evidence_bytes)
        metadata = create_metadata(
            build, evidence, evidence_bytes,
            expected_sha=args.expected_sha,
            expected_run_id=args.expected_run_id,
            expected_run_attempt=args.expected_run_attempt,
        )
        output_bytes = (json.dumps(metadata, sort_keys=True, separators=(",", ":")) + "\n").encode()
        with args.output.open("xb") as output:
            output.write(output_bytes)
        if args.github_output is not None:
            with args.github_output.open("a", encoding="utf-8") as output:
                output.write(f"version={metadata['version']}\n")
                output.write(f"source_sha={metadata['source_sha']}\n")
                output.write(f"evidence_sha256={metadata['paper_image_evidence_sha256']}\n")
                output.write(f"artifact_sha256={hashlib.sha256(output_bytes).hexdigest()}\n")
    except (EvidenceError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        message = str(exc) if isinstance(exc, EvidenceError) else "input or output is unavailable"
        print(f"paper-image-build-evidence: {message}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

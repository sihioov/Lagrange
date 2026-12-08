"""Read-only provenance check for a newly created release branch."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

if __package__:
    from .pr_route import RELEASE
    from .release_delivery import SOURCE, api, numeric, require
else:
    from pr_route import RELEASE
    from release_delivery import SOURCE, api, numeric, require

RELEASE_WORKFLOW = ".github/workflows/release-cut.yml"
DEVELOP_WORKFLOW = ".github/workflows/develop-ci.yml"
REQUIRED_GATE = "full-ci / required"
ZERO_SHA = "0" * 40
RETRY = ("No verified develop push for this SHA existed before release creation. "
         "Rerun after its CI succeeds only if that push predates this release; otherwise create a new "
         "release ref from an already-verified develop SHA.")


def timestamp(value):
    require(isinstance(value, str), "workflow timestamp is missing")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("workflow timestamp is malformed") from exc
    require(result.tzinfo is not None and result.utcoffset() is not None,
            "workflow timestamp must include a timezone")
    return result.astimezone(timezone.utc)


def verify_push_event(event, github_ref, github_sha):
    require(isinstance(event, dict), "push event is unavailable")
    branch = github_ref.removeprefix("refs/heads/") if isinstance(github_ref, str) else ""
    require(github_ref == f"refs/heads/{branch}" and RELEASE.fullmatch(branch) is not None
            and event.get("ref") == github_ref, "only release branch refs are accepted")
    require(event.get("created") is True and event.get("deleted") is False
            and event.get("forced") is False and event.get("before") == ZERO_SHA,
            "only an unforced release branch creation push is accepted")
    require(re.fullmatch(r"[0-9a-f]{40}", github_sha or "") is not None
            and event.get("after") == github_sha, "push after SHA must match GITHUB_SHA")
    return branch


def _release_cutoff(release_ref, commit, run_id):
    run_id = numeric(run_id)
    run = api(f"repos/{SOURCE}/actions/runs/{run_id}", "--method", "GET")
    require(isinstance(run, dict), "release run metadata is unavailable")
    branch = release_ref.removeprefix("refs/heads/")
    status_ok = (run.get("status") == "in_progress"
                 or (run.get("status") == "completed" and run.get("conclusion") == "success"))
    repository = run.get("head_repository")
    require(numeric(run.get("id")) == run_id and isinstance(repository, dict)
            and repository.get("full_name") == SOURCE and run.get("head_sha") == commit
            and run.get("head_branch") == branch and run.get("event") == "push"
            and run.get("path") == RELEASE_WORKFLOW and status_ok,
            "release run does not match this active creation push")
    created_at = run.get("created_at")
    return created_at, timestamp(created_at)


def _verified_gate(run_id, commit, latest_attempt):
    for attempt in range(latest_attempt, 0, -1):
        page = api(f"repos/{SOURCE}/actions/runs/{run_id}/attempts/{attempt}/jobs?per_page=100",
                   "--method", "GET")
        jobs = page.get("jobs") if isinstance(page, dict) else None
        require(isinstance(jobs, list) and type(page.get("total_count")) is int
                and page["total_count"] == len(jobs) and len(jobs) <= 100,
                "develop CI job listing is incomplete")
        gates = [job for job in jobs if isinstance(job, dict) and job.get("name") == REQUIRED_GATE]
        if gates:
            require(len(gates) == 1 and gates[0].get("status") == "completed"
                    and gates[0].get("conclusion") == "success" and gates[0].get("head_sha") == commit,
                    "develop full-ci / required job did not succeed for the exact SHA")
            return attempt, REQUIRED_GATE
    raise ValueError("develop full-ci / required job evidence is missing")


def resolve(event, github_ref, github_sha, run_id):
    verify_push_event(event, github_ref, github_sha)
    cutoff_text, cutoff = _release_cutoff(github_ref, github_sha, run_id)
    rows = api(
        f"repos/{SOURCE}/actions/workflows/develop-ci.yml/runs", "--method", "GET",
        "-f", "status=success", "-f", "event=push", "-f", "branch=develop",
        "-f", f"head_sha={github_sha}", "-f", f"created=<={cutoff_text}", "-f", "per_page=100",
    )
    runs = rows.get("workflow_runs") if isinstance(rows, dict) else None
    require(isinstance(runs, list) and type(rows.get("total_count")) is int
            and rows["total_count"] == len(runs) and len(runs) <= 100,
            "develop CI run listing is incomplete")

    candidates = []
    for run in runs:
        if not isinstance(run, dict):
            continue
        repository = run.get("head_repository")
        if (not isinstance(repository, dict) or repository.get("full_name") != SOURCE
                or run.get("path") != DEVELOP_WORKFLOW or run.get("head_sha") != github_sha
                or run.get("head_branch") != "develop" or run.get("event") != "push"
                or run.get("status") != "completed" or run.get("conclusion") != "success"):
            continue
        try:
            created = timestamp(run.get("created_at"))
            if created <= cutoff:
                candidates.append((created, run))
        except ValueError:
            continue

    for _, candidate in sorted(candidates, key=lambda item: item[0], reverse=True):
        try:
            candidate_id = numeric(candidate.get("id"))
            attempt, gate = _verified_gate(candidate_id, github_sha, numeric(candidate.get("run_attempt")))
        except ValueError:
            continue
        return {
            "release_ref": github_ref,
            "release_sha": github_sha,
            "cutoff": cutoff_text,
            "develop_sha": candidate["head_sha"],
            "develop_run_id": candidate_id,
            "develop_run_attempt": attempt,
            "develop_gate": gate,
            "develop_run_url": f"https://github.com/{SOURCE}/actions/runs/{candidate_id}",
        }
    raise ValueError(RETRY)


def _read_event(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("push event is unavailable or malformed") from exc


def _write_summary(evidence):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as summary:
        summary.write("## Release source CI check\n\n")
        summary.write(f"- Release SHA: `{evidence['release_sha']}`\n")
        summary.write(f"- Matching develop SHA: `{evidence['develop_sha']}`\n")
        summary.write(f"- Verified develop CI: [run {evidence['develop_run_id']}]"
                      f"({evidence['develop_run_url']}), attempt {evidence['develop_run_attempt']}\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sha")
    parser.add_argument("ref")
    parser.add_argument("run_id")
    parser.add_argument("event_path")
    args = parser.parse_args(argv)
    try:
        evidence = resolve(_read_event(args.event_path), args.ref, args.sha, args.run_id)
        _write_summary(evidence)
        print(json.dumps(evidence, sort_keys=True))
        return 0
    except ValueError as exc:
        print(f"release cut rejected: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

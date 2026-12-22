"""Validate the branch route and merge commit for a protected pull request."""

from collections.abc import Mapping
import json
import os
from pathlib import Path
import re
import subprocess
import sys


NUMBER = r"(?:0|[1-9][0-9]*)"
RELEASE = re.compile(rf"release/{NUMBER}\.{NUMBER}\.{NUMBER}")
WORK = re.compile(r"(feature|fix|hotfix)/[1-9][0-9]*-[a-z0-9]+(?:-[a-z0-9]+)*")
SHA = re.compile(r"[0-9a-f]{40}")
REPOSITORY = re.compile(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+")
PR_ACTIONS = ("opened", "reopened", "synchronize", "edited", "ready_for_review")
ALLOWED_SOURCES = {
    "main": {"release", "hotfix", "develop"},
    "develop": {"feature", "fix", "release", "hotfix", "main"},
    "release": {"fix", "hotfix"},
}


class RouteError(ValueError):
    """The event, checkout, or branch route failed validation."""


def check_route(head: str, base: str, *, same_repo: bool) -> str:
    if base in {"main", "develop"}:
        target = base
    elif RELEASE.fullmatch(base):
        target = "release"
    else:
        raise RouteError("base branch must be main, develop, or release/X.Y.Z")

    if head in {"main", "develop"}:
        source = head
    elif RELEASE.fullmatch(head):
        source = "release"
    elif work := WORK.fullmatch(head):
        source = work[1]
    else:
        raise RouteError("source branch must use a canonical work, promotion, or back-sync name")
    if source not in ALLOWED_SOURCES[target]:
        raise RouteError(f"source branch is not allowed for the {target} target")
    if source in {"main", "develop", "release", "hotfix"} and not same_repo:
        raise RouteError("promotion, back-sync, release, and hotfix branches must be in the base repository")
    return target


def commit(value: object) -> str:
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise RouteError("event must identify full commit SHAs")
    return value


def repository(value: object) -> tuple[str, str]:
    if not isinstance(value, dict):
        raise RouteError("event must identify both repositories")
    name, identifier = value.get("full_name"), value.get("id")
    if (not isinstance(name, str) or not REPOSITORY.fullmatch(name)
            or type(identifier) is not int or identifier < 1):
        raise RouteError("event contains an invalid repository identity")
    return name.lower(), str(identifier)


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "--no-replace-objects", *args], cwd=root, text=True, capture_output=True,
    )
    if result.returncode:
        raise RouteError("Git could not verify the pull request checkout")
    return result.stdout.strip()


def verify_event(env: Mapping[str, str]) -> str:
    if env.get("GITHUB_EVENT_NAME") != "pull_request":
        raise RouteError("a pull_request event is required")
    try:
        event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        pr = event["pull_request"]
        head, base = pr["head"], pr["base"]
        number = event["number"]
        action = event["action"]
        root = Path(env["GITHUB_WORKSPACE"])
    except (KeyError, TypeError, ValueError, OSError) as exc:
        raise RouteError("could not read the pull_request event or checkout path") from exc

    if (action not in PR_ACTIONS or type(number) is not int or number < 1
            or pr.get("number") != number or env.get("GITHUB_REF") != f"refs/pull/{number}/merge"):
        raise RouteError("event does not match the current pull request merge ref")

    if not isinstance(head, dict) or not isinstance(base, dict):
        raise RouteError("event must identify both branches")
    head_ref, base_ref = head.get("ref"), base.get("ref")
    if (not isinstance(head_ref, str) or head_ref != env.get("GITHUB_HEAD_REF")
            or not isinstance(base_ref, str) or base_ref != env.get("GITHUB_BASE_REF")):
        raise RouteError("event branch names do not match the pull request context")

    base_repo = repository(base.get("repo"))
    if (base_repo != repository(event.get("repository"))
            or base_repo != (env.get("GITHUB_REPOSITORY", "").lower(), env.get("GITHUB_REPOSITORY_ID"))):
        raise RouteError("event base repository does not match the workflow repository")
    head_repo = repository(head.get("repo"))

    merge_sha = commit(env.get("GITHUB_SHA"))
    base_sha = commit(base.get("sha"))
    head_sha = commit(head.get("sha"))
    if git(root, "rev-parse", "--verify", "HEAD^{commit}") != merge_sha:
        raise RouteError("checkout does not match the event merge SHA")
    if git(root, "rev-list", "--parents", "-n", "1", merge_sha).split() != [merge_sha, base_sha, head_sha]:
        raise RouteError("merge commit parents do not match the event base and head SHAs")

    return check_route(head_ref, base_ref, same_repo=head_repo == base_repo)


def main() -> int:
    try:
        target = verify_event(os.environ)
    except (RouteError, OSError) as exc:
        print(f"PR route check failed: {exc}", file=sys.stderr)
        return 1
    print(f"Pull request route accepted for {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

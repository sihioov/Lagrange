#!/usr/bin/env python3
"""Classify Develop PR and topic push changes and enforce their CI contracts."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
PROFILES = ("docs", "web", "python", "rust")
COMMON_INPUTS = {
    "Cargo.lock", "Cargo.toml", "package-lock.json", "package.json",
    "rust-toolchain.toml", "nt/pyproject.toml", "nt/uv.lock",
    "docs/contracts/owner-beta-paper-audit-projection-v1.json",
}
WEB_ROOTS = ("apps/web/app/", "apps/web/components/", "apps/web/tests/")
WEB_EXTENSIONS = {".css", ".js", ".json", ".jsx", ".scss", ".ts", ".tsx"}
PYTHON_TEST_ROOTS = (
    "nt/backtest-worker/tests/", "nt/custom-data/tests/", "nt/live-node/tests/",
    "nt/strategies/tests/", "nt/tests/",
)
SHA = re.compile(r"^[0-9a-f]{40}$")
SAFE_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,254}$")


class DevelopCiError(Exception):
    """An invalid input or failed selected check."""


@dataclass(frozen=True)
class Change:
    status: str
    path: str


@dataclass(frozen=True)
class Analysis:
    full: bool
    profiles: frozenset[str]
    reason: str
    baseline_sha: str | None = None
    changes: tuple[Change, ...] = ()


def git(root: Path, *args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", *args], cwd=root, text=True, encoding="utf-8", errors="surrogateescape",
        capture_output=True, check=False,
    )
    if check and result.returncode:
        raise DevelopCiError("git could not verify the requested commit graph")
    return result.stdout


def commit_sha(value: str, label: str) -> str:
    if not SHA.fullmatch(value):
        raise DevelopCiError(f"{label} must be a full commit SHA")
    return value


def current_head(root: Path, expected: str) -> str:
    expected = commit_sha(expected, "expected checkout SHA")
    if git(root, "rev-parse", "--verify", "HEAD^{commit}").strip() != expected:
        raise DevelopCiError("checked out HEAD does not match the event SHA")
    return expected


def safe_base(root: Path, value: str) -> str:
    if not value or not (SHA.fullmatch(value) or SAFE_REF.fullmatch(value)):
        raise DevelopCiError("manual fast mode requires a safe comparison ref or commit SHA")
    if any(part in value for part in ("..", "//", "@{")) or value.endswith((".", "/")):
        raise DevelopCiError("manual fast mode requires a safe comparison ref or commit SHA")
    if SHA.fullmatch(value) or value.startswith(("refs/", "origin/")):
        candidates = (value,)
    else:
        candidates = (f"refs/remotes/origin/{value}", f"refs/heads/{value}", value)
    for candidate in candidates:
        resolved = git(root, "rev-parse", "--verify", "--end-of-options", f"{candidate}^{{commit}}", check=False).strip()
        if SHA.fullmatch(resolved):
            return resolved
    raise DevelopCiError("comparison base did not resolve to a commit")


def event_json(path: str | None) -> dict[str, Any]:
    try:
        value = json.loads(Path(path or "").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise DevelopCiError("GitHub event JSON could not be read") from exc
    if not isinstance(value, dict):
        raise DevelopCiError("GitHub event JSON must be an object")
    return value


def pr_commits(root: Path, event: dict[str, Any], expected_sha: str) -> tuple[str, str]:
    pr = event.get("pull_request")
    if not isinstance(pr, dict) or not isinstance(pr.get("base"), dict) or not isinstance(pr.get("head"), dict):
        raise DevelopCiError("pull request event is missing pinned base/head commits")
    base_sha = commit_sha(str(pr["base"].get("sha", "")), "pull request base SHA")
    head_sha = commit_sha(str(pr["head"].get("sha", "")), "pull request head SHA")
    merge_sha = commit_sha(expected_sha, "expected checkout SHA")
    parents = git(root, "rev-list", "--parents", "-n", "1", merge_sha).strip().split()
    if parents != [merge_sha, base_sha, head_sha]:
        raise DevelopCiError("synthetic checkout parents do not match pinned PR base and head")
    return base_sha, head_sha


def changes_between(root: Path, old_sha: str, new_sha: str) -> tuple[Change, ...]:
    fields = git(root, "diff", "--name-status", "-z", "--no-renames", old_sha, new_sha, "--").split("\0")
    if fields and fields[-1] == "":
        fields.pop()
    if len(fields) % 2:
        raise DevelopCiError("git returned an incomplete changed-path list")
    return tuple(Change(fields[i], fields[i + 1]) for i in range(0, len(fields), 2))


def classify(changes: tuple[Change, ...]) -> Analysis:
    if not changes:
        return Analysis(True, frozenset(), "empty-change-set")
    selected: set[str] = set()
    for change in changes:
        path = change.path
        pure = PurePosixPath(path)
        if change.status not in {"A", "M"} or pure.is_absolute() or ".." in pure.parts or "\\" in path:
            return Analysis(True, frozenset(), "deleted-or-ambiguous-path")
        if path in COMMON_INPUTS:
            return Analysis(True, frozenset(), "shared-build-input")
        if path.startswith("docs/reviews/") and pure.suffix == ".md" or path == "docs/ROADMAP.md":
            selected.add("docs")
        elif path.startswith("apps/web/") and path != "apps/web/package.json":
            if path.startswith(WEB_ROOTS) and pure.suffix in WEB_EXTENSIONS:
                selected.add("web")
            else:
                return Analysis(True, frozenset(), "web-build-input")
        elif path.startswith(PYTHON_TEST_ROOTS) and pure.suffix == ".py":
            selected.add("python")
        elif path.startswith("crates/domain/tests/") and pure.parent == PurePosixPath("crates/domain/tests") and pure.suffix == ".rs":
            selected.add("rust")
        else:
            return Analysis(True, frozenset(), "unclassified-path")
    if not selected:
        return Analysis(True, frozenset(), "empty-selection")
    return Analysis(False, frozenset(selected), "classified")


def analyze(
    root: Path, *, event_name: str, event_file: str | None, expected_sha: str,
    compare_base: str,
) -> Analysis:
    actual = current_head(root, expected_sha)
    event = event_json(event_file)
    if event_name == "pull_request":
        base_sha, head_sha = pr_commits(root, event, actual)
        if event["pull_request"]["base"].get("ref") != "develop":
            return Analysis(True, frozenset(), "non-develop-target")
    elif event_name == "workflow_dispatch":
        base_sha, head_sha = safe_base(root, compare_base), actual
    elif event_name == "push":
        ref = event.get("ref")
        if not isinstance(ref, str) or not re.fullmatch(r"refs/heads/(?:feature|fix|hotfix)/.+", ref):
            return Analysis(True, frozenset(), "non-topic-push")
        before = event.get("before")
        after = event.get("after")
        zero_sha = "0" * 40
        created = event.get("created") is True and before == zero_sha and after == actual
        pinned_base = safe_base(root, compare_base) if compare_base else None
        if event.get("forced") is True:
            return Analysis(True, frozenset(), "forced-push")
        if created:
            branch_kind = ref.split("/", 3)[2]
            if branch_kind == "fix":
                return Analysis(True, frozenset(), "ambiguous-new-fix-base")
            if pinned_base:
                merge_base = pinned_base
                is_ancestor = subprocess.run(
                    ["git", "merge-base", "--is-ancestor", merge_base, actual], cwd=root,
                    text=True, encoding="utf-8", errors="replace", capture_output=True, check=False,
                )
                if is_ancestor.returncode != 0:
                    return Analysis(True, frozenset(), "pinned-topic-base-not-ancestor")
            else:
                base_ref = "develop" if branch_kind == "feature" else "main"
                try:
                    base_sha = safe_base(root, base_ref)
                except DevelopCiError:
                    return Analysis(True, frozenset(), "missing-topic-base")
                merge_base = git(root, "merge-base", base_sha, actual, check=False).strip()
                if not SHA.fullmatch(merge_base):
                    return Analysis(True, frozenset(), "unrelated-topic-history")
            changes = changes_between(root, merge_base, actual)
            result = classify(changes)
            if result.full:
                return Analysis(True, frozenset(), result.reason, merge_base, changes)
            profiles = result.profiles | {"rust"}
            return Analysis(False, frozenset(profiles), "classified-topic-push", merge_base, changes)
        if not isinstance(before, str) or not SHA.fullmatch(before) or before == zero_sha or after != actual:
            return Analysis(True, frozenset(), "ambiguous-push-range")
        if pinned_base and pinned_base != before:
            return Analysis(True, frozenset(), "pinned-push-base-mismatch")
        baseline = pinned_base or before
        is_ancestor = subprocess.run(
            ["git", "merge-base", "--is-ancestor", baseline, actual], cwd=root,
            text=True, encoding="utf-8", errors="replace", capture_output=True, check=False,
        )
        if is_ancestor.returncode != 0:
            return Analysis(True, frozenset(), "non-fast-forward-push")
        changes = changes_between(root, baseline, actual)
        result = classify(changes)
        if result.full:
            return Analysis(True, frozenset(), result.reason, baseline, changes)
        profiles = result.profiles | {"rust"}
        return Analysis(False, frozenset(profiles), "classified-topic-push", baseline, changes)
    else:
        return Analysis(True, frozenset(), "unknown-event")
    merge_base = git(root, "merge-base", base_sha, head_sha, check=False).strip()
    if not SHA.fullmatch(merge_base):
        raise DevelopCiError("comparison commits have no available merge base")
    branch_changes = changes_between(root, merge_base, head_sha)
    baseline = base_sha if event_name == "pull_request" else merge_base
    changes = changes_between(root, baseline, actual)
    if event_name == "pull_request" and set(branch_changes) != set(changes):
        return Analysis(True, frozenset(), "merge-paths-differ", baseline, changes)
    result = classify(changes)
    return Analysis(result.full, result.profiles, result.reason, baseline, changes)


def write_selection(result: Analysis) -> None:
    output_path = os.environ.get("GITHUB_OUTPUT")
    if not output_path:
        return
    values = {
        "full": str(result.full).lower(),
        "baseline_sha": result.baseline_sha or "",
    }
    values.update({f"select_{profile}": str(profile in result.profiles).lower() for profile in PROFILES})
    values["reason"] = result.reason
    with Path(output_path).open("a", encoding="utf-8") as output:
        output.writelines(f"{name}={value}\n" for name, value in values.items())


def check_diff_whitespace(root: Path, result: Analysis) -> None:
    assert result.baseline_sha
    process = subprocess.run(
        ["git", "diff", "--check", result.baseline_sha, "HEAD", "--"],
        cwd=root, text=True, encoding="utf-8", errors="replace", capture_output=True, check=False,
    )
    if process.returncode:
        sys.stderr.write(process.stdout + process.stderr)
        raise DevelopCiError("changed lines contain whitespace errors")


def markdown_destinations(markdown: str) -> list[str]:
    try:
        from markdown_it import MarkdownIt
    except ImportError as exc:
        raise DevelopCiError("markdown-it-py is required for the docs check") from exc
    destinations: list[str] = []
    for token in MarkdownIt("commonmark").parse(markdown):
        for child in token.children or ():
            if child.type == "link_open":
                destinations.append(str(child.attrGet("href") or ""))
            elif child.type == "image":
                destinations.append(str(child.attrGet("src") or ""))
    return destinations


def local_target(root: Path, markdown_path: Path, href: str) -> Path | None:
    parsed = urlsplit(href)
    if parsed.scheme or href.startswith("//") or not parsed.path:
        return None
    path = Path(unquote(parsed.path))
    target = root / path.relative_to(path.anchor) if path.is_absolute() else markdown_path.parent / path
    resolved = target.resolve()
    try:
        resolved.relative_to(root.resolve())
    except ValueError as exc:
        raise DevelopCiError(f"Markdown reference escapes the repository: {href}") from exc
    return resolved


def git_file(root: Path, commit: str, path: str) -> str | None:
    result = subprocess.run(
        ["git", "show", f"{commit}:{path}"], cwd=root, text=True,
        encoding="utf-8", errors="replace", capture_output=True, check=False,
    )
    return result.stdout if result.returncode == 0 else None


def check_docs(root: Path, result: Analysis) -> None:
    if result.full or "docs" not in result.profiles:
        raise DevelopCiError("verified selection does not include the docs profile")
    check_diff_whitespace(root, result)
    assert result.baseline_sha
    for change in result.changes:
        if not (change.path.startswith("docs/reviews/") or change.path == "docs/ROADMAP.md"):
            continue
        old = git_file(root, result.baseline_sha, change.path) or ""
        new = (root / change.path).read_text(encoding="utf-8")
        added_links = Counter(markdown_destinations(new)) - Counter(markdown_destinations(old))
        markdown_path = root / change.path
        for href, count in added_links.items():
            for _ in range(count):
                target = local_target(root, markdown_path, href)
                if target is not None and not target.exists():
                    raise DevelopCiError(f"new Markdown reference does not resolve: {change.path}: {href}")


def check_python_syntax(root: Path, result: Analysis) -> None:
    if result.full or "python" not in result.profiles:
        raise DevelopCiError("verified selection does not include the Python profile")
    for change in result.changes:
        if not change.path.startswith(PYTHON_TEST_ROOTS) or not change.path.endswith(".py"):
            continue
        path = root / change.path
        if not path.is_file():
            raise DevelopCiError(f"changed Python file is missing from the tested checkout: {change.path}")
        try:
            compile(path.read_bytes(), change.path, "exec")
        except (OSError, UnicodeError, SyntaxError) as exc:
            raise DevelopCiError(f"Python syntax check failed: {change.path}: {exc}") from exc


def aggregate(needs: dict[str, Any]) -> tuple[bool, str]:
    classify_job = needs.get("classify")
    outputs = classify_job.get("outputs") if isinstance(classify_job, dict) else None
    if not isinstance(outputs, dict) or classify_job.get("result") != "success":
        return False, "classifier did not succeed"
    full = outputs.get("full")
    if full not in {"true", "false"}:
        return False, "classifier full-selection output is invalid"
    selected: set[str] = set()
    for name in PROFILES:
        value = outputs.get(f"select_{name}")
        if value not in {"true", "false"}:
            return False, f"classifier selection output is invalid: {name}"
        if value == "true":
            selected.add(name)
    expected = {name: "skipped" for name in (*PROFILES, "full-ci")}
    if full == "true":
        if selected:
            return False, "full selection unexpectedly included fast profiles"
        expected["full-ci"] = "success"
    else:
        if not selected:
            return False, "fast selection is empty"
        expected["full-ci"] = "skipped"
        expected.update({name: "success" for name in selected})
    for name, state in expected.items():
        job = needs.get(name)
        if not isinstance(job, dict) or job.get("result") != state:
            actual = job.get("result") if isinstance(job, dict) else "missing"
            return False, f"{name} result was {actual!r}; expected {state}"
    return True, "all selected checks succeeded"


def add_event_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--event-name", default=os.environ.get("GITHUB_EVENT_NAME", ""))
    parser.add_argument("--event-file", default=os.environ.get("GITHUB_EVENT_PATH"))
    parser.add_argument("--workspace", type=Path, default=ROOT)
    parser.add_argument("--expected-sha", default=os.environ.get("GITHUB_SHA", ""))
    parser.add_argument("--compare-base", default=os.environ.get("COMPARE_BASE", ""))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("classify", "check-docs", "check-python"):
        child = commands.add_parser(command)
        add_event_args(child)
    aggregate_parser = commands.add_parser("aggregate")
    aggregate_parser.add_argument("--needs-json", default=os.environ.get("NEEDS_JSON", ""))
    aggregate_parser.add_argument("--check-name", default="develop-required")
    args = parser.parse_args(argv)
    try:
        if args.command == "aggregate":
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", args.check_name):
                raise DevelopCiError("aggregate check name is invalid")
            needs = json.loads(args.needs_json)
            if not isinstance(needs, dict):
                raise DevelopCiError("job results JSON must be an object")
            ok, message = aggregate(needs)
            print(f"{args.check_name}: {message}")
            return 0 if ok else 1
        root = args.workspace.resolve()
        result = analyze(
            root, event_name=args.event_name, event_file=args.event_file,
            expected_sha=args.expected_sha, compare_base=args.compare_base,
        )
        if args.command == "classify":
            write_selection(result)
            print(json.dumps({"full": result.full, "profiles": sorted(result.profiles), "reason": result.reason}))
        elif args.command == "check-docs":
            check_docs(root, result)
        elif args.command == "check-python":
            check_python_syntax(root, result)
        print(f"{args.command}: verified {result.reason}")
        return 0
    except (DevelopCiError, json.JSONDecodeError) as exc:
        print(f"develop-ci: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Produce a checked, immutable build version and source-provenance record.

QA callers must provide a private SQLite ledger on durable storage outside the
checkout. The ledger is deliberately explicit: GitHub Actions caches are not a
candidate-number authority and must not be used for this path.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import stat
import subprocess
import sys
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
SHA_PATTERN = re.compile(r"^[0-9a-f]{40}(?:[0-9a-f]{24})?$")
BASE_VERSION_PATTERN = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
SEMVER_PATTERN = re.compile(
    r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)"
    r"(?:-((?:0|[1-9][0-9]*|[0-9A-Za-z-]*[A-Za-z-][0-9A-Za-z-]*)"
    r"(?:\.(?:0|[1-9][0-9]*|[0-9A-Za-z-]*[A-Za-z-][0-9A-Za-z-]*))*))?"
    r"(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$"
)
POSITIVE_DECIMAL_PATTERN = re.compile(r"^[1-9][0-9]*$")
RELEASE_BRANCH_PATTERN = re.compile(r"^refs/heads/release/(.+)$")
PRODUCTION_TAG_PATTERN = re.compile(r"^refs/tags/v(.+)$")
PULL_MERGE_REF_PATTERN = re.compile(r"^refs/pull/([1-9][0-9]*)/merge$")
LEDGER_SCHEMA_VERSION = 1


class BuildVersionError(Exception):
    """An expected input, Git, or ledger validation failure."""


class Stage(str, Enum):
    DEV = "dev"
    QA = "qa"
    PRODUCTION = "production"


@dataclass(frozen=True)
class SemVer:
    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] | None
    build: tuple[str, ...] | None


@dataclass(frozen=True)
class BranchRef:
    name: str


@dataclass(frozen=True)
class TagRef:
    version: str


@dataclass(frozen=True)
class PullRequestMergeRef:
    number: int


SourceRef = BranchRef | TagRef | PullRequestMergeRef


@dataclass(frozen=True)
class Source:
    ref: str
    sha: str


@dataclass(frozen=True)
class GitHubRun:
    run_id: int
    run_attempt: int


@dataclass(frozen=True)
class QACandidate:
    ordinal: int


@dataclass(frozen=True)
class BuildRecord:
    schema_version: int
    version: str
    stage: str
    source: Source
    github: GitHubRun
    qa: QACandidate | None


def validate_full_sha(value: str) -> str:
    if not SHA_PATTERN.fullmatch(value):
        raise BuildVersionError("Git did not provide a full lowercase commit SHA")
    return value


def parse_semver(value: str) -> SemVer:
    match = SEMVER_PATTERN.fullmatch(value)
    if match is None:
        raise BuildVersionError(f"invalid SemVer: {value!r}")
    major, minor, patch, prerelease, build = match.groups()
    return SemVer(
        major=int(major),
        minor=int(minor),
        patch=int(patch),
        prerelease=tuple(prerelease.split(".")) if prerelease is not None else None,
        build=tuple(build.split(".")) if build is not None else None,
    )


def parse_package_version(value: Any) -> str:
    if not isinstance(value, str) or BASE_VERSION_PATTERN.fullmatch(value) is None:
        raise BuildVersionError("root package.json version must be strict X.Y.Z SemVer")
    return value


def compare_precedence(left: str, right: str) -> int:
    """Compare SemVer precedence; build metadata is intentionally ignored."""
    lhs = parse_semver(left)
    rhs = parse_semver(right)
    base_l = (lhs.major, lhs.minor, lhs.patch)
    base_r = (rhs.major, rhs.minor, rhs.patch)
    if base_l != base_r:
        return -1 if base_l < base_r else 1
    if lhs.prerelease is None and rhs.prerelease is not None:
        return 1
    if rhs.prerelease is None and lhs.prerelease is not None:
        return -1
    if lhs.prerelease is None or rhs.prerelease is None:
        return 0
    for lhs_part, rhs_part in zip(lhs.prerelease, rhs.prerelease):
        if lhs_part == rhs_part:
            continue
        lhs_numeric = lhs_part.isascii() and lhs_part.isdigit()
        rhs_numeric = rhs_part.isascii() and rhs_part.isdigit()
        if lhs_numeric and rhs_numeric:
            return -1 if int(lhs_part) < int(rhs_part) else 1
        if lhs_numeric != rhs_numeric:
            return -1 if lhs_numeric else 1
        return -1 if lhs_part < rhs_part else 1
    if len(lhs.prerelease) == len(rhs.prerelease):
        return 0
    return -1 if len(lhs.prerelease) < len(rhs.prerelease) else 1


def parse_source_ref(value: str) -> SourceRef:
    if not isinstance(value, str) or not value or value.startswith("-"):
        raise BuildVersionError("source ref must be a full Git ref")
    if value.startswith("refs/heads/"):
        branch = value.removeprefix("refs/heads/")
        if not branch:
            raise BuildVersionError("source branch name is empty")
        _git_check_ref(value)
        return BranchRef(branch)
    tag_match = PRODUCTION_TAG_PATTERN.fullmatch(value)
    if tag_match:
        version = tag_match.group(1)
        parse_package_version(version)
        _git_check_ref(value)
        return TagRef(version)
    pull_match = PULL_MERGE_REF_PATTERN.fullmatch(value)
    if pull_match:
        _git_check_ref(value)
        return PullRequestMergeRef(int(pull_match.group(1)))
    raise BuildVersionError("source ref must be refs/heads/…, refs/tags/vX.Y.Z, or refs/pull/N/merge")


def format_version(stage: Stage, base_version: str, sha: str, qa_ordinal: int | None = None) -> str:
    base = parse_package_version(base_version)
    full_sha = validate_full_sha(sha)
    if stage is Stage.DEV:
        if qa_ordinal is not None:
            raise BuildVersionError("development versions do not take a QA ordinal")
        result = f"{base}-dev+g{full_sha[:8]}"
    elif stage is Stage.QA:
        if type(qa_ordinal) is not int or qa_ordinal <= 0:
            raise BuildVersionError("QA versions require a positive candidate ordinal")
        result = f"{base}-rc.{qa_ordinal}+g{full_sha[:8]}"
    elif stage is Stage.PRODUCTION:
        if qa_ordinal is not None:
            raise BuildVersionError("production versions do not take a QA ordinal")
        result = f"{base}+g{full_sha[:8]}"
    else:
        raise BuildVersionError("unsupported build stage")
    parse_semver(result)
    return result


def parse_positive_decimal(value: str) -> int:
    if POSITIVE_DECIMAL_PATTERN.fullmatch(value) is None:
        raise argparse.ArgumentTypeError("must be a positive canonical decimal integer")
    return int(value)


def _git(root: Path, *args: str, check: bool = True) -> str:
    completed = subprocess.run(
        ["git", "-C", str(root), *args],
        text=True,
        capture_output=True,
        check=False,
    )
    if check and completed.returncode != 0:
        raise BuildVersionError("Git ref validation failed")
    return completed.stdout.strip()


def _git_check_ref(ref: str) -> None:
    completed = subprocess.run(
        ["git", "check-ref-format", ref],
        text=True,
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise BuildVersionError("source ref is not a valid Git ref")


def checked_out_sha(root: Path) -> str:
    value = _git(root, "rev-parse", "--verify", "HEAD^{commit}")
    return validate_full_sha(value)


def _git_bytes(root: Path, *args: str) -> bytes:
    completed = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        check=False,
    )
    if completed.returncode != 0:
        raise BuildVersionError("Git source lookup failed")
    return completed.stdout


def _resolve_ref(root: Path, ref: str) -> str:
    value = _git(root, "show-ref", "--verify", "--hash", ref, check=False)
    if value:
        return validate_full_sha(value)
    raise BuildVersionError("the declared source ref is not present in the checkout")


def _resolve_branch(root: Path, ref: str, branch_name: str) -> str:
    local_ref = f"refs/heads/{branch_name}"
    remote_ref = f"refs/remotes/origin/{branch_name}"
    local = subprocess.run(
        ["git", "-C", str(root), "show-ref", "--verify", "--hash", local_ref],
        text=True,
        capture_output=True,
        check=False,
    )
    if local.returncode == 0:
        resolved = validate_full_sha(local.stdout.strip())
    else:
        resolved = _resolve_ref(root, remote_ref)
    if resolved != checked_out_sha(root):
        raise BuildVersionError(f"source ref {ref!r} does not identify checked-out HEAD")
    return resolved


def _read_event(event_file: Path) -> dict[str, Any]:
    try:
        event = json.loads(event_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BuildVersionError("GitHub event data is unavailable or malformed") from exc
    if not isinstance(event, dict):
        raise BuildVersionError("GitHub event data must be a JSON object")
    return event


def _push_event_matches(
    event_file: Path | None,
    source_ref: str,
    head_sha: str,
    *,
    require_after: bool,
) -> bool:
    if event_file is None:
        return False
    event = _read_event(event_file)
    push_fields = {"ref", "after", "deleted"}
    if not any(field in event for field in push_fields):
        return False
    if event.get("ref") != source_ref:
        raise BuildVersionError("GitHub push event ref does not match the declared source ref")
    if event.get("deleted") is not False:
        raise BuildVersionError("deleted or unspecified GitHub refs cannot produce build records")
    if require_after:
        try:
            after_sha = validate_full_sha(event["after"])
        except (KeyError, TypeError) as exc:
            raise BuildVersionError("GitHub push event lacks a full after SHA") from exc
        if after_sha != head_sha:
            raise BuildVersionError("GitHub push event after SHA does not match checked-out HEAD")
    return True


def _event_pr_pair(event_file: Path, expected_number: int) -> tuple[str, str, str | None]:
    event = _read_event(event_file)
    if not isinstance(event.get("pull_request"), dict):
        raise BuildVersionError("GitHub event does not contain pull request data")
    pull = event["pull_request"]
    if pull.get("number", event.get("number")) != expected_number:
        raise BuildVersionError("GitHub event pull request number does not match source ref")
    try:
        base_sha = validate_full_sha(pull["base"]["sha"])
        head_sha = validate_full_sha(pull["head"]["sha"])
        merge_sha = pull.get("merge_commit_sha")
        if merge_sha is not None:
            merge_sha = validate_full_sha(merge_sha)
    except (KeyError, TypeError) as exc:
        raise BuildVersionError("GitHub event lacks full pull request base/head SHAs") from exc
    return base_sha, head_sha, merge_sha


def _resolve_pull_request_ref(root: Path, ref: str, number: int, event_file: Path | None) -> str:
    if event_file is None:
        raise BuildVersionError("pull request refs require trusted GitHub event base/head data")
    base_sha, head_sha, event_merge_sha = _event_pr_pair(event_file, number)
    current_sha = checked_out_sha(root)
    if event_merge_sha is not None:
        if event_merge_sha != current_sha:
            raise BuildVersionError("GitHub pull request merge SHA does not match checked-out HEAD")
        resolved = event_merge_sha
    else:
        candidates = (ref, f"refs/remotes/pull/{number}/merge")
        resolved: str | None = None
        for candidate in candidates:
            result = subprocess.run(
                ["git", "-C", str(root), "show-ref", "--verify", "--hash", candidate],
                text=True,
                capture_output=True,
                check=False,
            )
            if result.returncode == 0:
                resolved = validate_full_sha(result.stdout.strip())
                break
        if resolved is None or resolved != current_sha:
            raise BuildVersionError("the fetched pull request merge ref does not identify checked-out HEAD")
    parents_text = _git(root, "rev-list", "--parents", "-n", "1", resolved)
    parents = parents_text.split()[1:]
    if parents != [base_sha, head_sha]:
        raise BuildVersionError("pull request merge commit parents do not match event base/head SHAs")
    return resolved


def _main_refs(root: Path) -> tuple[str, ...]:
    for ref in ("refs/remotes/origin/main", "refs/heads/main"):
        result = subprocess.run(
            ["git", "-C", str(root), "show-ref", "--verify", "--hash", ref],
            text=True,
            capture_output=True,
            check=False,
        )
        if result.returncode == 0:
            return (validate_full_sha(result.stdout.strip()),)
    return ()


def _is_ancestor(root: Path, ancestor: str, descendant: str) -> bool:
    result = subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", ancestor, descendant],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode == 0:
        return True
    if result.returncode == 1:
        return False
    raise BuildVersionError("Git history is incomplete; fetch the required main ancestry")


def verify_source_relation(
    root: Path,
    stage: Stage,
    source_ref: str,
    *,
    event_file: Path | None = None,
) -> str:
    parsed_ref = parse_source_ref(source_ref)
    head_sha = checked_out_sha(root)
    if stage is Stage.QA:
        match = RELEASE_BRANCH_PATTERN.fullmatch(source_ref)
        if not isinstance(parsed_ref, BranchRef) or match is None:
            raise BuildVersionError("QA builds require refs/heads/release/X.Y.Z")
        parse_package_version(match.group(1))
        if _push_event_matches(event_file, source_ref, head_sha, require_after=True):
            return head_sha
        return _resolve_branch(root, source_ref, parsed_ref.name)
    if stage is Stage.PRODUCTION:
        if not isinstance(parsed_ref, TagRef):
            raise BuildVersionError("production builds require refs/tags/vX.Y.Z")
        _push_event_matches(event_file, source_ref, head_sha, require_after=False)
        tag_sha = _git(root, "rev-parse", "--verify", f"{source_ref}^{{commit}}")
        validate_full_sha(tag_sha)
        if tag_sha != head_sha:
            raise BuildVersionError("peeled production tag does not identify checked-out HEAD")
        main_refs = _main_refs(root)
        if not main_refs or not any(_is_ancestor(root, tag_sha, main_sha) for main_sha in main_refs):
            raise BuildVersionError("production tag target is not contained in fetched main history")
        return tag_sha
    if stage is not Stage.DEV:
        raise BuildVersionError("unsupported build stage")
    if isinstance(parsed_ref, BranchRef):
        if parsed_ref.name.startswith("release/") and RELEASE_BRANCH_PATTERN.fullmatch(source_ref):
            raise BuildVersionError("release branch builds must use the QA stage")
        if parsed_ref.name.startswith("refs/"):
            raise BuildVersionError("invalid branch ref")
        if _push_event_matches(event_file, source_ref, head_sha, require_after=True):
            return head_sha
        return _resolve_branch(root, source_ref, parsed_ref.name)
    if isinstance(parsed_ref, PullRequestMergeRef):
        return _resolve_pull_request_ref(root, source_ref, parsed_ref.number, event_file)
    raise BuildVersionError("development builds require a branch or pull request merge ref")


def _private_ledger_path(path_value: str | Path, repo_root: Path) -> Path:
    path = Path(path_value)
    if not path.is_absolute() or path != Path(os.path.abspath(path)):
        raise BuildVersionError("QA ledger path must be absolute and normalized")
    if not path.name or path.name in {".", ".."}:
        raise BuildVersionError("QA ledger path must name a file")
    parent = path.parent
    try:
        parent_stat = parent.stat()
        parent_real = parent.resolve(strict=True)
    except OSError as exc:
        raise BuildVersionError("QA ledger parent directory must already exist") from exc
    if parent_real != parent:
        raise BuildVersionError("QA ledger parent directory must not traverse a symlink")
    if not stat.S_ISDIR(parent_stat.st_mode) or parent_stat.st_uid != os.geteuid():
        raise BuildVersionError("QA ledger parent must be a directory owned by the current user")
    if stat.S_IMODE(parent_stat.st_mode) & 0o077:
        raise BuildVersionError("QA ledger parent directory must be private (mode 0700 or stricter)")
    repo_real = repo_root.resolve(strict=True)
    try:
        path.relative_to(repo_real)
    except ValueError:
        pass
    else:
        raise BuildVersionError("QA ledger must be outside the source checkout")
    try:
        file_stat = path.lstat()
    except FileNotFoundError:
        flags = os.O_CREAT | os.O_EXCL | os.O_RDWR
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        try:
            descriptor = os.open(path, flags, 0o600)
        except FileExistsError:
            file_stat = path.lstat()
        except OSError as exc:
            raise BuildVersionError("QA ledger file could not be created securely") from exc
        else:
            os.close(descriptor)
            file_stat = path.lstat()
    if not stat.S_ISREG(file_stat.st_mode) or stat.S_ISLNK(file_stat.st_mode):
        raise BuildVersionError("QA ledger must be a regular file, not a symlink")
    if file_stat.st_uid != os.geteuid() or stat.S_IMODE(file_stat.st_mode) & 0o077:
        raise BuildVersionError("QA ledger file must be user-owned and private (mode 0600 or stricter)")
    if file_stat.st_nlink != 1:
        raise BuildVersionError("QA ledger must not have additional hard links")
    return path


def reserve_rc_ordinal(ledger_path: str | Path, repo_root: Path, version: str, sha: str) -> int:
    """Reserve one version-scoped QA ordinal transactionally and idempotently."""
    parse_package_version(version)
    source_sha = validate_full_sha(sha)
    path = _private_ledger_path(ledger_path, repo_root)
    try:
        connection = sqlite3.connect(path, timeout=30, isolation_level=None)
        connection.execute("PRAGMA busy_timeout = 30000")
        connection.execute("PRAGMA synchronous = FULL")
        connection.execute("BEGIN IMMEDIATE")
        current_schema = connection.execute("PRAGMA user_version").fetchone()[0]
        if current_schema not in (0, LEDGER_SCHEMA_VERSION):
            raise BuildVersionError("QA ledger has an unsupported schema version")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS qa_candidate (
                version TEXT NOT NULL,
                source_sha TEXT NOT NULL,
                ordinal INTEGER NOT NULL CHECK (ordinal > 0),
                CONSTRAINT uq_qa_candidate_version_sha UNIQUE (version, source_sha),
                CONSTRAINT uq_qa_candidate_version_ordinal UNIQUE (version, ordinal)
            )
            """
        )
        if current_schema == 0:
            connection.execute(f"PRAGMA user_version = {LEDGER_SCHEMA_VERSION}")
        existing = connection.execute(
            "SELECT ordinal FROM qa_candidate WHERE version = ? AND source_sha = ?",
            (version, source_sha),
        ).fetchone()
        if existing is not None:
            ordinal = int(existing[0])
        else:
            next_ordinal = connection.execute(
                "SELECT COALESCE(MAX(ordinal), 0) + 1 FROM qa_candidate WHERE version = ?",
                (version,),
            ).fetchone()[0]
            connection.execute(
                "INSERT INTO qa_candidate(version, source_sha, ordinal) VALUES (?, ?, ?)",
                (version, source_sha, int(next_ordinal)),
            )
            ordinal = int(next_ordinal)
        connection.commit()
        return ordinal
    except BuildVersionError:
        if "connection" in locals():
            connection.rollback()
        raise
    except (sqlite3.Error, OSError) as exc:
        if "connection" in locals():
            connection.rollback()
        raise BuildVersionError("QA ledger transaction failed") from exc
    finally:
        if "connection" in locals():
            connection.close()


def load_base_version(root: Path) -> str:
    try:
        package_bytes = _git_bytes(root, "show", "HEAD:package.json")
        working_bytes = (root / "package.json").read_bytes()
        package = json.loads(package_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BuildVersionError("root package.json is unavailable or malformed") from exc
    if package_bytes != working_bytes:
        raise BuildVersionError("working root package.json does not match checked-out HEAD")
    if not isinstance(package, dict):
        raise BuildVersionError("root package.json must contain an object")
    return parse_package_version(package.get("version"))


def create_record(
    *,
    root: Path,
    stage: Stage,
    source_ref: str,
    run_id: int,
    run_attempt: int,
    ledger_path: str | Path | None = None,
    event_file: Path | None = None,
) -> BuildRecord:
    if type(run_id) is not int or run_id <= 0:
        raise BuildVersionError("GitHub run ID must be a positive integer")
    if type(run_attempt) is not int or run_attempt <= 0:
        raise BuildVersionError("GitHub run attempt must be a positive integer")
    base_version = load_base_version(root)
    sha = verify_source_relation(root, stage, source_ref, event_file=event_file)
    parsed_ref = parse_source_ref(source_ref)
    if stage is Stage.QA:
        if not isinstance(parsed_ref, BranchRef):
            raise BuildVersionError("QA builds require a release branch")
        branch_match = RELEASE_BRANCH_PATTERN.fullmatch(source_ref)
        if branch_match is None:
            raise BuildVersionError("QA builds require refs/heads/release/X.Y.Z")
        if branch_match.group(1) != base_version:
            raise BuildVersionError("QA release branch version does not match root package.json")
        if ledger_path is None:
            raise BuildVersionError("QA builds require an explicit durable --rc-ledger path")
        ordinal = reserve_rc_ordinal(ledger_path, root, base_version, sha)
        qa = QACandidate(ordinal)
    else:
        if ledger_path is not None:
            raise BuildVersionError("--rc-ledger is only valid for QA builds")
        if stage is Stage.PRODUCTION:
            if not isinstance(parsed_ref, TagRef):
                raise BuildVersionError("production builds require a version tag")
            if parsed_ref.version != base_version:
                raise BuildVersionError("production tag version does not match root package.json")
        qa = None
    return BuildRecord(
        schema_version=1,
        version=format_version(stage, base_version, sha, qa.ordinal if qa else None),
        stage=stage.value,
        source=Source(ref=source_ref, sha=sha),
        github=GitHubRun(run_id=run_id, run_attempt=run_attempt),
        qa=qa,
    )


def record_json(record: BuildRecord) -> str:
    return json.dumps(asdict(record), sort_keys=True, separators=(",", ":"))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=[stage.value for stage in Stage], required=True)
    parser.add_argument("--source-ref", required=True, help="full Git ref for the checked-out source")
    parser.add_argument("--github-run-id", type=parse_positive_decimal, required=True)
    parser.add_argument("--github-run-attempt", type=parse_positive_decimal, required=True)
    parser.add_argument("--rc-ledger", help="absolute path to the private durable QA RC SQLite ledger")
    parser.add_argument("--event-file", type=Path, help="GitHub event JSON; required for refs/pull/N/merge")
    parser.add_argument("--repo-root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        event_file = args.event_file
        if event_file is None and os.environ.get("GITHUB_EVENT_PATH"):
            event_file = Path(os.environ["GITHUB_EVENT_PATH"])
        record = create_record(
            root=args.repo_root,
            stage=Stage(args.stage),
            source_ref=args.source_ref,
            run_id=args.github_run_id,
            run_attempt=args.github_run_attempt,
            ledger_path=args.rc_ledger,
            event_file=event_file,
        )
    except BuildVersionError as exc:
        print(f"build-version: {exc}", file=sys.stderr)
        return 2
    print(record_json(record))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

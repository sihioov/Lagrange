from __future__ import annotations

import hashlib
import copy
import json
import os
import re
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from urllib.parse import urlsplit

import yaml
ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = ROOT / ".github" / "workflows"
SHA_ACTION = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")
CACHE_SHA = "27d5ce7f107fe9357f9df03efb73ab90386fccae"
R4_VERIFICATION_JOB = "r4-verification-build"
DELETED_EVENT_GUARD = "${{ github.event.deleted != true }}"
REQUIRED_EVENT_GUARD = "${{ always() && github.event.deleted != true }}"
TOPIC_PUSH_EXEMPTION = (
    "github.event_name == 'push' && "
    "(startsWith(github.ref, 'refs/heads/feature/') || "
    "startsWith(github.ref, 'refs/heads/fix/'))"
)
PAPER_TOPIC_PUSH_GUARD = (
    "${{ github.event.deleted != true && !(" + TOPIC_PUSH_EXEMPTION + ") }}"
)
TOPIC_REQUIRED_NAME = (
    "${{ " + TOPIC_PUSH_EXEMPTION + " && 'branch-build-and-tests' || 'required' }}"
)
TOPIC_PUSH_PAPER_JOBS = {
    "paper-image-integration",
    "paper-lifecycle-fast",
    "paper-root-preflight",
}
R4_TRIGGER = "${{ github.event_name == 'workflow_dispatch' && inputs.r4_verification_build }}"
R4_JOB_TRIGGER = "${{ github.event.deleted != true && github.event_name == 'workflow_dispatch' && inputs.r4_verification_build }}"
CACHE_SAVE_WORKFLOW_PREFIX = "startsWith(github.workflow_ref, 'sihioov/Lagrange/.github/workflows/ci.yml@')"
CACHE_SAVE_EVENT_GUARD = (
    CACHE_SAVE_WORKFLOW_PREFIX + " && "
    "((github.event_name == 'push' && github.ref == 'refs/heads/main') "
    "|| github.event_name == 'workflow_dispatch')"
)
CI_PUSH_CONCURRENCY_GROUP = (
    "ci-${{ github.workflow }}-${{ github.event_name == 'push' && github.run_id || github.ref }}"
)
DEVELOP_PUSH_CONCURRENCY_GROUP = (
    "develop-${{ github.workflow }}-${{ github.event_name == 'push' && github.run_id || github.ref }}"
)
RESEARCH_SMOKE_PUSH_CONCURRENCY_GROUP = (
    "research-smoke-${{ github.event_name == 'push' && github.run_id || github.ref }}"
)
R4_UPLOAD_ACTION = "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02"
R4_DELIVERY_PATHS = [
    "${{ runner.temp }}/r4-verification-build/delivery/verify_approved_simulation",
    "${{ runner.temp }}/r4-verification-build/delivery/provenance.json",
    "${{ runner.temp }}/r4-verification-build/delivery/owner-beta-simulation-runner",
    "${{ runner.temp }}/r4-verification-build/delivery/simulation-runner-provenance.json",
]
R4_PROOF_DELIVERY_PATHS = [
    "${{ runner.temp }}/r4-verification-build/proof-delivery/verify_approved_simulation_connection",
    "${{ runner.temp }}/r4-verification-build/proof-delivery/connection-proof-provenance.json",
]
R4_PROOF_UPLOAD_NAME = "r4-connection-proof-${{ github.sha }}"
PAPER_BUILD_EVIDENCE_IF = "${{ success() && github.event_name == 'push' && github.ref == 'refs/heads/develop' }}"
PAPER_BUILD_EVIDENCE_NAME = "paper-image-dev-build-evidence-${{ github.sha }}-${{ github.run_id }}-${{ github.run_attempt }}"
PAPER_BUILD_EVIDENCE_PATH = "${{ runner.temp }}/paper-image-dev-build-evidence.json"
PAPER_D1_CACHE_JOB = "paper-d1-cache-save"
PAPER_D1_CACHE_PATH = "${{ runner.temp }}/lagrange-paper-d1-cache/cache.bin"
PAPER_D1_CACHE_DOWNLOAD = "actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093"
PAPER_D1_CACHE_MANUAL = (
    "github.event_name == 'workflow_dispatch' && inputs.paper_d1_cache "
    "&& github.repository == 'sihioov/Lagrange' && " + CACHE_SAVE_WORKFLOW_PREFIX
    + " && startsWith(github.ref, 'refs/heads/')"
)
PAPER_D1_CACHE_SAVE_TRIGGER = (
    "${{ !cancelled() && github.event.deleted != true && " + PAPER_D1_CACHE_MANUAL
    + " && needs.required.result == 'success' && needs.paper-image-integration.result == 'success'"
    " && needs.paper-lifecycle-fast.result == 'success' && needs.paper-root-preflight.result == 'success'"
    + " && needs.paper-image-integration.outputs.cache_artifact_id != '' }}"
)
DEV_WORKFLOW = "paper-lifecycle-dev.yml"
DEV_UPLOAD_STEP = {
    "id": "paper-dev-upload",
    "name": "Upload the lifecycle images for the dev loop",
    "uses": R4_UPLOAD_ACTION,
    "with": {
        "name": "paper-lifecycle-dev-images-${{ github.sha }}",
        "path": "${{ runner.temp }}/paper-lifecycle-dev-images/",
        "retention-days": "3",
        "if-no-files-found": "error",
    },
}
# The single named job-permission exception: the dev loop reads one stored artifact.
JOB_PERMISSION_EXCEPTIONS = {
    (DEV_WORKFLOW, "run-fixture"): {"contents": "read", "actions": "read"},
}
CARGO_DOWNLOAD_PATHS = {
    "~/.cargo/registry/index", "~/.cargo/registry/cache", "~/.cargo/registry/src",
    "~/.cargo/git/db", "~/.cargo/git/checkouts",
}
CACHE_TARGETS = {
    "clippy": "${{ runner.temp }}/lagrange-cargo-target-clippy",
    "workspace-tests": "${{ runner.temp }}/lagrange-cargo-target-workspace",
    "postgres-integration-validation": "${{ runner.temp }}/lagrange-cargo-target-postgres",
    "research-smoke": "${{ runner.temp }}/lagrange-cargo-target-smoke",
}
CACHE_RUNTIME_ENVS = {
    "clippy": {"CARGO_TARGET_DIR": "lagrange-cargo-target-clippy"},
    "web": {"NPM_CONFIG_CACHE": "lagrange-npm-cache-web"},
    "workspace-tests": {
        "CARGO_TARGET_DIR": "lagrange-cargo-target-workspace",
        "UV_CACHE_DIR": "lagrange-uv-cache-workspace",
    },
    "python-tests": {"UV_CACHE_DIR": "lagrange-uv-cache-python"},
    "postgres-integration-validation": {"CARGO_TARGET_DIR": "lagrange-cargo-target-postgres"},
    "research-smoke": {"CARGO_TARGET_DIR": "lagrange-cargo-target-smoke"},
}
CACHE_FIRST_CONSUMERS = {
    "clippy": "rust-install",
    "web": "npm-cache-identity",
    "workspace-tests": "rust-install",
    "python-tests": "python-tools-install",
    "postgres-integration-validation": "rust-install",
    "research-smoke": "rust-install",
}
R4_V2_DB_TESTS = (
    (
        "jobqueue-owner-beta-simulation-v2-migration",
        "-p job-queue --test owner_beta_simulation_v2_migration",
        "crates/job-queue/tests/owner_beta_simulation_v2_migration.rs",
        (
            "v2_defaults_are_admitted_and_any_v2_history_refuses_down",
            "v1_pair_bytes_survive_v2_up_down_and_reupgrade",
        ),
    ),
    (
        "jobqueue-owner-beta-simulation-v2-execution",
        "-p job-queue --test owner_beta_simulation_v2_execution",
        "crates/job-queue/tests/owner_beta_simulation_v2_execution.rs",
        (
            "all_five_exact_defaults_have_strict_versioned_queue_bindings",
            "v2_publication_stores_both_original_members_and_reconciles_the_exact_pair",
            "v2_failures_cancellation_lease_loss_expiry_and_recovery_never_publish_partial_pairs",
            "v2_invalid_claim_settlement_requires_exact_supported_identity_and_live_claim",
        ),
    ),
    (
        "api-owner-beta-simulations-v2",
        "-p api-server --test http_owner_beta_simulations_v2",
        "crates/api-server/tests/http_owner_beta_simulations_v2.rs",
        (
            "v2_five_default_strategies_keep_version_metadata_in_run_and_list",
            "v2_success_pairs_read_all_defaults_and_preserve_v1_history",
            "v2_foreign_and_missing_are_indistinguishable_and_revocation_keeps_cancel",
            "v2_readers_reject_corrupt_mixed_and_truncated_pair_members_atomically",
        ),
    ),
)
R4_V1_SIMULATION_TESTS = {
    "jobqueue-owner-beta-simulation-execution": (
        "r4_actor_rls_and_hash_isolation",
        "r4_role_grants_and_forced_rls",
        "r4_success_pair_is_one_commit",
        "r4_partial_pair_and_transaction_failure_hidden",
        "r4_typed_claim_and_generic_exclusion",
        "r4_lease_retry_exhaustion_and_zombie",
        "r4_cancel_wins_and_late_publish_denied",
        "r4_migration_up_down_guards",
        "r4_read_revalidates_both_profiles",
        "r4_entitlement_covers_every_consumed_session",
        "r4_failure_settlement_retries_only_infrastructure_errors",
        "r4_commit_unknown_reconciliation",
        "r4_invalid_claim_is_terminal_and_attempt_fenced",
        "r4_invalid_recovery_is_terminal_and_continues_to_valid_jobs",
        "r4_frozen_config_edits_allow_failure_cancel_recovery_and_publication",
        "official_owner_filter_and_exact_attempt_heartbeat",
    ),
    "api-owner-beta-simulation-replay": (
        "http::owner_beta_simulations::tests::simulation_durable_replay_and_intent_binding",
    ),
    "api-owner-beta-simulations": (
        "simulation_owner_admission_and_closed_body",
        "simulation_http_cross_owner_list_get_cancel_pair",
        "simulation_same_hash_independent_ownership",
        "simulation_pair_only_after_atomic_success",
        "simulation_cancel_publish_and_lease_races",
        "simulation_entitlement_revoke_and_safe_errors",
        "simulation_generic_surfaces_stay_separate",
    ),
}
R4_CHILD_TESTS = (
    "child_request_and_pair_wire_are_bounded_and_strict",
    "child_dispatch_uses_checked_version_and_keeps_the_v1_transport_envelope",
    "fixture_process_uses_clean_environment_and_returns_handshake",
    "fixture_process_escalates_reaps_leader_and_leaves_no_live_group_member",
    "fixture_process_cleans_descendant_after_leader_exits",
    "proc_stat_read_ignores_a_task_reaped_after_open",
    "fixture_process_cancellation_reaps_the_owned_group",
    "fixture_process_enforces_stdout_limit_while_reading",
    "quickly_exiting_oversized_child_remains_output_too_large_after_join",
    "broken_child_stdin_cannot_be_accepted_as_successful_input_delivery",
)
R4_CHILD_PREVIOUS_TESTS = tuple(
    name
    for name in R4_CHILD_TESTS
    if name != "child_dispatch_uses_checked_version_and_keeps_the_v1_transport_envelope"
)


class UniqueBaseLoader(yaml.BaseLoader):
    def construct_mapping(self, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in result:
                raise AssertionError(f"duplicate workflow key: {key}")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def load_workflow(name: str) -> tuple[Path, dict]:
    path = WORKFLOWS / name
    if not path.is_file():
        raise AssertionError(f"missing workflow: {path.relative_to(ROOT)}")
    parsed = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueBaseLoader)
    if not isinstance(parsed, dict):
        raise AssertionError(f"workflow is not a mapping: {name}")
    return path, parsed


def action_uses(workflow: dict) -> list[str]:
    return [
        step["uses"]
        for job in workflow.get("jobs", {}).values()
        for step in job.get("steps", [])
        if "uses" in step
    ]


def command_lines(job: dict) -> list[str]:
    return [line.strip() for step in job["steps"] for line in step.get("run", "").splitlines()]


def assert_r4_verification_job(workflow: dict) -> None:
    dispatch = workflow["on"]["workflow_dispatch"]
    verification_input = dispatch["inputs"]["r4_verification_build"]
    assert verification_input == {
        "description": "Build the focused R4 verification binary from this source revision.",
        "required": "false",
        "default": "false",
        "type": "boolean",
    }, "R4 verification build must remain opt-in and default false"

    job = workflow["jobs"][R4_VERIFICATION_JOB]
    assert job.get("if") == R4_JOB_TRIGGER, "R4 verification job trigger broadened"
    assert job.get("permissions") == {"contents": "read"}, "R4 verification job permissions expanded"
    assert job.get("runs-on") == "ubuntu-latest", "R4 verification job runner changed"
    assert job.get("timeout-minutes") == "90", "R4 verification job timeout changed"
    assert set(job) == {
        "if", "permissions", "runs-on", "timeout-minutes", "steps"
    }, "R4 verification job gained inputs or execution scope"
    steps = job["steps"]
    assert len(steps) == 4, "R4 verification job steps changed"
    assert steps[0] == {
        "uses": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
        "with": {"ref": "${{ github.sha }}", "persist-credentials": "false"},
    }, "R4 verification checkout must use the pinned, credential-free source revision"
    assert steps[1] == {
        "name": "Build and verify the source-only R4 binary",
        "run": "bash scripts/ci/build-r4-verification.sh",
    }, "R4 verification job build command or step environment changed"
    assert steps[2].get("name") == "Upload the R4 binary and provenance", (
        "original four-file R4 artifact must stay immediately after the build"
    )
    assert steps[3].get("name") == "Upload the R4 connection proof and provenance", (
        "the separate proof artifact must be the final R4 job step"
    )


def assert_ci_deleted_event_guards(workflow: dict) -> None:
    for job_id, job in workflow["jobs"].items():
        if job_id == PAPER_D1_CACHE_JOB:
            expected = PAPER_D1_CACHE_SAVE_TRIGGER
        elif job_id == "required":
            expected = REQUIRED_EVENT_GUARD
        elif job_id == R4_VERIFICATION_JOB:
            expected = R4_JOB_TRIGGER
        elif job_id in TOPIC_PUSH_PAPER_JOBS:
            expected = PAPER_TOPIC_PUSH_GUARD
        else:
            expected = DELETED_EVENT_GUARD
        assert job.get("if") == expected, f"CI job {job_id} lacks its deleted-event guard"


def assert_initial_release_validation(workflow: dict) -> None:
    checks = [
        step for step in workflow["jobs"]["policy"]["steps"]
        if step.get("name") == "Validate the initial release SHA against develop history"
    ]
    assert len(checks) == 1, "initial release push must have one develop ancestry check"
    check = checks[0]
    assert check.get("if") == (
        "${{ github.event_name == 'push' && github.event.created == true "
        "&& startsWith(github.ref, 'refs/heads/release/') }}"
    ), "only the first release push should validate its cut SHA"
    assert "git fetch --no-tags --unshallow origin refs/heads/develop:refs/remotes/origin/develop" in check.get("run", ""), (
        "initial release validation must fetch full develop history"
    )
    assert 'git merge-base --is-ancestor "$GITHUB_SHA" refs/remotes/origin/develop' in check.get("run", ""), (
        "initial release SHA must be reachable from develop"
    )


def assert_release_version_validation(workflow: dict) -> None:
    checks = [
        step for step in workflow["jobs"]["policy"]["steps"]
        if step.get("name") == "Validate release version against the pinned result"
    ]
    assert len(checks) == 1, "release pushes and release PR routes must check their version"
    check = checks[0]
    assert check.get("if") == (
        "${{ github.event.deleted != true && ((github.event_name == 'push' "
        "&& startsWith(github.ref, 'refs/heads/release/')) || (github.event_name == 'pull_request' "
        "&& (startsWith(github.event.pull_request.base.ref, 'release/') || "
        "(github.event.pull_request.base.ref == 'main' "
        "&& startsWith(github.event.pull_request.head.ref, 'release/'))))) }}"
    ), "version validation must cover release pushes, release-target PRs, and release-to-main PRs"
    run = check.get("run", "")
    assert "from scripts.ci.build_version import load_base_version" in run, (
        "release validation must use the committed root version loader"
    )
    assert "load_base_version(Path.cwd())" in run, "release validation must use committed package.json"
    assert "branch_version != package_version" in run, "release ref must match the canonical package version"
    assert 'checked_out_sha != expected_sha' in run, "release version must bind to the pinned event SHA"
    assert 'GITHUB_BASE_REF' in run and 'GITHUB_HEAD_REF' in run, "release PR version must use the merged result route"
    assert "GITHUB_SHA" in run, "release validation must use the event SHA"
    assert "--rc-ledger" not in run, "direct release push validation must not require QA ledger state"
    policy_checkout = next(
        step for step in workflow["jobs"]["policy"]["steps"]
        if step.get("uses", "").startswith("actions/checkout@")
    )
    assert policy_checkout.get("with", {}).get("ref") == "${{ github.sha }}", (
        "release version validation must inspect the event-pinned push or merged-result SHA"
    )


def assert_release_push_concurrency(workflow: dict) -> None:
    assert_push_concurrency(
        workflow,
        CI_PUSH_CONCURRENCY_GROUP,
        "${{ github.event_name == 'pull_request' }}",
    )


def assert_push_concurrency(workflow: dict, expected_group: str, expected_cancel: object) -> None:
    concurrency = workflow["concurrency"]
    assert concurrency.get("group") == expected_group, "every push needs a unique concurrency group"
    assert concurrency.get("cancel-in-progress") == expected_cancel, "PR/dispatch cancellation policy changed"


def assert_artifact_upload_policy(workflow_name: str, workflow: dict) -> None:
    uploads = [
        (job_id, step)
        for job_id, job in workflow["jobs"].items()
        for step in job.get("steps", [])
        if step.get("uses", "").startswith("actions/upload-artifact@")
    ]
    if workflow_name == DEV_WORKFLOW:
        assert len(uploads) == 1 and uploads[0][0] == "build-images", (
            "only the one dev image artifact may be uploaded, from build-images"
        )
        assert uploads[0][1] == DEV_UPLOAD_STEP, (
            "dev image artifact action, name, path, or retention changed"
        )
        ids = [step.get("id") for step in workflow["jobs"]["build-images"]["steps"]]
        index = ids.index("paper-dev-upload")
        assert ids[index - 1:index + 2] == ["paper-dev-images", "paper-dev-upload", "paper-fixture"], (
            "dev image artifact must follow the image save and precede the genuine fixture"
        )
        assert not any(
            step.get("uses", "").startswith("actions/download-artifact@")
            for job in workflow["jobs"].values() for step in job.get("steps", [])
        ), "dev loop downloads only through its checked gh lookup"
        return
    if workflow_name != "ci.yml":
        assert not uploads, "artifact uploads are not approved in this workflow"
        return

    assert len(uploads) == 5, (
        "only the two exact optional R4 artifacts, architecture render, Paper dev evidence, "
        "and Paper D1 cache handoff may be uploaded"
    )
    cache_handoff = {
        "id": "paper-d1-cache-handoff",
        "name": "Transfer the public compiler cache to the post-CI save job",
        "if": "${{ success() && steps.paper-images.outputs.cache_sha256 != '' }}",
        "timeout-minutes": "5",
        "continue-on-error": "true",
        "uses": R4_UPLOAD_ACTION,
        "with": {
            "name": "paper-d1-cache-${{ github.sha }}-${{ github.run_id }}-${{ github.run_attempt }}",
            "path": PAPER_D1_CACHE_PATH,
            "if-no-files-found": "error",
            "retention-days": "1",
            "compression-level": "0",
        },
    }
    assert ("paper-image-integration", cache_handoff) in uploads, "Paper D1 cache handoff scope changed"
    uploads.remove(("paper-image-integration", cache_handoff))
    downloads = [
        (job_id, step["with"])
        for job_id, job in workflow["jobs"].items()
        for step in job.get("steps", [])
        if step.get("uses", "").startswith("actions/download-artifact@")
    ]
    assert downloads == [(PAPER_D1_CACHE_JOB, {
        "artifact-ids": "${{ needs.paper-image-integration.outputs.cache_artifact_id }}",
        "path": "${{ runner.temp }}/lagrange-paper-d1-cache",
        "merge-multiple": "true",
    })], "Paper D1 cache download must consume the one artifact from the current run"
    paper_evidence = [
        (job_id, step) for job_id, step in uploads
        if step.get("name") == "Upload development Paper image build evidence"
    ]
    assert len(paper_evidence) == 1 and paper_evidence[0][0] == "paper-image-integration", (
        "Paper build evidence upload must stay in the required Paper image job"
    )
    paper_upload = paper_evidence[0][1]
    assert paper_upload == {
        "id": "paper-image-upload",
        "name": "Upload development Paper image build evidence",
        "if": PAPER_BUILD_EVIDENCE_IF,
        "uses": R4_UPLOAD_ACTION,
        "with": {
            "name": PAPER_BUILD_EVIDENCE_NAME,
            "path": PAPER_BUILD_EVIDENCE_PATH,
            "if-no-files-found": "error",
            "retention-days": "1",
        },
    }, "Paper evidence artifact action, scope, path, or retention changed"
    paper_steps = workflow["jobs"]["paper-image-integration"]["steps"]
    build_step = next(step for step in paper_steps if step.get("id") == "paper-build-evidence")
    summary_step = next(step for step in paper_steps
                        if step.get("name") == "Summarize development Paper image build evidence")
    image_step = next(step for step in paper_steps if step.get("id") == "paper-images")
    assert build_step.get("if") == PAPER_BUILD_EVIDENCE_IF, (
        "Paper build version must be created only after a successful develop push"
    )
    assert summary_step.get("if") == PAPER_BUILD_EVIDENCE_IF, (
        "Paper build summary must be written only after a successful develop push and upload"
    )
    assert paper_steps.index(image_step) < paper_steps.index(build_step) < paper_steps.index(paper_upload) < paper_steps.index(summary_step), (
        "Paper build evidence must follow the existing image build and summarize after upload"
    )
    architecture = [
        (job_id, step) for job_id, step in uploads
        if step.get("name") == "Upload architecture render outputs"
    ]
    assert len(architecture) == 1 and architecture[0][0] == "web", (
        "architecture artifact must stay in the Web job"
    )
    architecture_step = architecture[0][1]
    assert architecture_step == {
        "name": "Upload architecture render outputs",
        "if": "always()",
        "uses": R4_UPLOAD_ACTION,
        "with": {
            "name": "r5-architecture-${{ github.sha }}-${{ github.run_id }}-${{ github.run_attempt }}",
            "path": "${{ runner.temp }}/r5-architecture-output/",
            "if-no-files-found": "error",
            "retention-days": "7",
        },
    }, "architecture artifact action, scope, paths, or retention changed"
    web_steps = workflow["jobs"]["web"]["steps"]
    architecture_index = web_steps.index(architecture_step)
    assert architecture_index > 0 and web_steps[architecture_index - 1] == {
        "name": "Render architecture diagrams locally in the hosted VM",
        "timeout-minutes": "5",
        "run": "python3 scripts/ci/render-architecture.py",
    }, "architecture upload must immediately follow the bounded local renderer"
    uploads = [entry for entry in uploads if entry not in (architecture[0], paper_evidence[0])]
    assert all(job_id == R4_VERIFICATION_JOB for job_id, _ in uploads), (
        "artifact upload moved outside the optional R4 source-only job"
    )
    job_steps = workflow["jobs"][R4_VERIFICATION_JOB]["steps"]
    original_step, proof_step = job_steps[-2:]
    assert uploads == [
        (R4_VERIFICATION_JOB, original_step),
        (R4_VERIFICATION_JOB, proof_step),
    ], "the original artifact must precede the separate proof artifact as the last two steps"
    assert original_step.get("name") == "Upload the R4 binary and provenance", (
        "original R4 artifact name or upload order changed"
    )
    assert original_step.get("uses") == R4_UPLOAD_ACTION, "unapproved artifact upload action"
    assert original_step.get("if") == "success()", "original artifact upload must be success-only"
    assert original_step.get("with") == {
        "name": "r4-verification-${{ github.sha }}",
        "path": "\n".join(R4_DELIVERY_PATHS) + "\n",
        "if-no-files-found": "error",
        "retention-days": "1",
        "compression-level": "0",
    }, "original R4 artifact name, fixed delivery paths, or retention policy changed"
    assert proof_step.get("name") == "Upload the R4 connection proof and provenance", (
        "proof artifact name or upload order changed"
    )
    assert proof_step.get("uses") == R4_UPLOAD_ACTION, "unapproved proof artifact upload action"
    assert proof_step.get("if") == "success()", "proof artifact upload must run only after successful verification"
    assert proof_step.get("with") == {
        "name": R4_PROOF_UPLOAD_NAME,
        "path": "\n".join(R4_PROOF_DELIVERY_PATHS) + "\n",
        "if-no-files-found": "error",
        "retention-days": "1",
        "compression-level": "0",
    }, "proof artifact name, fixed delivery paths, or retention policy changed"
    assert not any(
        candidate.get("uses", "").startswith("actions/download-artifact@")
        for candidate in job_steps
    ), "R4 verification job cannot consume an artifact input"


def assert_runner_env_context(workflow: dict) -> None:
    # runner is available in step env/with, but not workflow or job env.
    locations = [("workflow", workflow.get("env", {}))]
    locations.extend((f"job {job_id}", job.get("env", {})) for job_id, job in workflow["jobs"].items())
    for location, env in locations:
        for value in env.values():
            for expression in re.findall(r"\$\{\{(.*?)\}\}", value, re.DOTALL):
                expression = re.sub(r"'(?:[^']|'')*'", "", expression)
                assert not re.search(r"\brunner\b", expression, re.IGNORECASE), f"runner context unavailable in {location} env"


def assert_cache_runtime_env(job_id: str, job: dict) -> None:
    if job_id not in CACHE_RUNTIME_ENVS:
        return
    steps = job["steps"]
    initializer = next(step for step in steps if step.get("id") == "cache-epoch")
    script = initializer["run"]
    for variable, suffix in CACHE_RUNTIME_ENVS[job_id].items():
        assert variable not in job.get("env", {}), "cache path must be initialized at runtime"
        line = f"printf '{variable}=%s/{suffix}\\n' \"$RUNNER_TEMP\" >>\"$GITHUB_ENV\""
        assert line in script, "runtime cache path initializer missing or mismatched"
        assert script.index("\nfi\n") < script.index(line), "namespace validation must precede cache env writes"
    assert not re.search(r"\$(?:\{)?(?:CARGO_TARGET_DIR|NPM_CONFIG_CACHE|UV_CACHE_DIR)\b", script), "persisted cache env must not be consumed in its initializer step"
    consumer = next(step for step in steps if step.get("id") == CACHE_FIRST_CONSUMERS[job_id])
    assert steps.index(initializer) < steps.index(consumer), "cache env must be initialized before consumer"
    for step in steps:
        if step.get("uses", "").startswith("actions/cache/"):
            assert steps.index(initializer) < steps.index(step), "cache env must be initialized before consumer"


def assert_cache_policy(workflow: dict, workflow_name: str = "") -> None:
    assert_runner_env_context(workflow)
    for job_id, job in workflow["jobs"].items():
        expected = JOB_PERMISSION_EXCEPTIONS.get((workflow_name, job_id), {"contents": "read"})
        assert job.get("permissions", {"contents": "read"}) == expected, "job permissions expanded"
        steps = job.get("steps", [])
        ids = [step["id"] for step in steps if "id" in step]
        assert len(ids) == len(set(ids)), "duplicate step id"
        by_id = {step["id"]: step for step in steps if "id" in step}
        if workflow_name != "develop-ci.yml":
            assert_cache_runtime_env(job_id, job)
        for step in steps:
            use = step.get("uses", "")
            if step.get("run"):
                assert "cache-hit" not in step.get("if", ""), "cache hit must not skip a command"
                assert step.get("continue-on-error") != "true", "check failure must not be masked"
            if use.startswith("actions/setup-node@"):
                assert "cache" not in step.get("with", {}), "duplicate implicit npm cache"
                assert step.get("with", {}).get("package-manager-cache") == "false", "automatic npm cache must be disabled"
            if not use.startswith("actions/cache"):
                continue
            assert use in {f"actions/cache/restore@{CACHE_SHA}", f"actions/cache/save@{CACHE_SHA}"}, "unapproved cache action"
            assert step.get("continue-on-error") == "true", "cache failures need real-command fallback"
            if workflow_name in {"", "ci.yml"} and (job_id, step.get("id")) in {
                ("paper-image-integration", "paper-d1-cache-restore"),
                (PAPER_D1_CACHE_JOB, "paper-d1-cache-save"),
            }:
                saving = job_id == PAPER_D1_CACHE_JOB
                operation = "save" if saving else "restore"
                key_source = (
                    "needs.paper-image-integration.outputs.cache_key" if saving
                    else "steps.paper-d1-cache-key.outputs.key"
                )
                assert use == f"actions/cache/{operation}@{CACHE_SHA}"
                assert step["with"] == {"path": PAPER_D1_CACHE_PATH, "key": "${{ " + key_source + " }}"}
                continue
            paths = set(step["with"]["path"].strip().splitlines())
            allowed = set(CARGO_DOWNLOAD_PATHS) | {
                *CACHE_TARGETS.values(),
                "${{ runner.temp }}/lagrange-npm-cache-web/_cacache",
                "${{ runner.temp }}/lagrange-uv-cache-workspace",
                "${{ runner.temp }}/lagrange-uv-cache-python",
                "${{ runner.temp }}/lagrange-smoke-build-cache/import/research-worker",
                "${{ runner.temp }}/lagrange-smoke-build-cache/import/candidate-runner",
            }
            assert paths and paths <= allowed, "cache path not allowlisted"
            if step["id"].startswith("cargo-download"):
                assert paths == CARGO_DOWNLOAD_PATHS, "public Cargo path set changed"
            if step["id"].startswith("cargo-target"):
                assert paths == {CACHE_TARGETS[job_id]}, "Cargo target is not job-private"
            kind = step["id"].rsplit("-", 1)[0]
            if kind not in {"cargo-download", "cargo-target"}:
                expected_paths = {
                    ("web", "npm"): "${{ runner.temp }}/lagrange-npm-cache-web/_cacache",
                    ("workspace-tests", "uv"): "${{ runner.temp }}/lagrange-uv-cache-workspace",
                    ("python-tests", "uv"): "${{ runner.temp }}/lagrange-uv-cache-python",
                    ("research-smoke", "docker-worker"): "${{ runner.temp }}/lagrange-smoke-build-cache/import/research-worker",
                    ("research-smoke", "docker-candidate"): "${{ runner.temp }}/lagrange-smoke-build-cache/import/candidate-runner",
                }
                assert (job_id, kind) in expected_paths, "cache kind/job not allowlisted"
                assert paths == {expected_paths[job_id, kind]}, "cache path belongs to another job or kind"
            assert step["with"].get("key"), "cache key missing"
            if "/save@" in use:
                restore_id = step["id"].removesuffix("-save") + "-restore"
                restore = by_id[restore_id]
                condition = step.get("if", "")
                assert condition.count("||") == 1, "save condition expands event/trust boundary"
                for required in (
                    "success()", "github.repository == 'sihioov/Lagrange'",
                    "github.event_name == 'push'", "github.event_name == 'workflow_dispatch'",
                    f"steps.{restore_id}.outcome == 'success'",
                    f"steps.{restore_id}.outputs.cache-hit != 'true'",
                ):
                    assert required in condition, "save trust/miss condition missing"
                if workflow_name in {"", "ci.yml"}:
                    assert condition.endswith(f"&& {CACHE_SAVE_EVENT_GUARD}"), (
                        "cache saves must come only from the original CI workflow's main pushes "
                        "or existing workflow_dispatch"
                    )
                assert step["with"]["path"] == restore["with"]["path"], "cold/warm path versions differ"
                assert step["with"]["key"] == restore["with"]["key"], "restore/save keys differ"
                assert "restore-keys" not in step["with"]
            else:
                assert step["with"].get("restore-keys"), "compatible restore prefix missing"
                assert "if" not in step, "restores must remain unconditional"


class WorkflowContractTests(unittest.TestCase):
    def test_r4_simulation_contract_pin_matches_document_sql_and_fixtures(self) -> None:
        contract_source = (
            ROOT / "crates/job-queue/src/owner_beta/simulation/contract.rs"
        ).read_text(encoding="utf-8")
        constant_match = re.search(
            r'pub const APPROVED_CONTRACT_SHA256:\s*&str\s*=\s*"(?P<value>sha256:[^"]+)"',
            contract_source,
        )
        self.assertIsNotNone(constant_match, "approved contract hash constant is missing")
        assert constant_match is not None
        approved_hash = constant_match.group("value")
        self.assertRegex(approved_hash, r"^sha256:[0-9a-f]{64}$")

        contract_document = (
            ROOT
            / "docs/superpowers/plans/2026-10-23-r4-price-only-simulation-contract-draft.md"
        )
        self.assertTrue(contract_document.is_file(), "adopted simulation contract document is missing")
        document_hash = "sha256:" + hashlib.sha256(contract_document.read_bytes()).hexdigest()
        self.assertEqual(approved_hash, document_hash)

        sql = (ROOT / "migrations/0063_owner_beta_price_only_simulations.up.sql").read_text(
            encoding="utf-8"
        )
        predicates = (
            (
                "run CHECK",
                re.compile(
                    r"CONSTRAINT\s+owner_beta_simulation_runs_contract_hash_check\s+"
                    r"CHECK\s*\(\s*contract_document_sha256\s*=\s*"
                    r"'(?P<value>sha256:[0-9a-f]+)'\s*\)",
                    re.DOTALL,
                ),
            ),
            (
                "jobs insert guard",
                re.compile(
                    r"payload_json\s*->>\s*'contract_document_sha256'\s+"
                    r"IS DISTINCT FROM\s*'(?P<value>sha256:[0-9a-f]+)'",
                    re.DOTALL,
                ),
            ),
        )

        def assert_contract_predicates(sql_text: str) -> None:
            for label, pattern in predicates:
                match = pattern.search(sql_text)
                if match is None:
                    raise AssertionError(f"missing {label} contract predicate")
                if match.group("value") != approved_hash:
                    raise AssertionError(f"{label} contract pin differs from approved document")

        assert_contract_predicates(sql)

        legacy_66_hex = (
            "sha256:8c5c6bf7f07de09f14f1e1e5eaa2b6479be4b10e8b98ed5a89a280ac95568e87cd"
        )
        self.assertEqual(len(legacy_66_hex.removeprefix("sha256:")), 66)
        for label, pattern in predicates:
            with self.subTest(mutated_predicate=label):
                match = pattern.search(sql)
                self.assertIsNotNone(match)
                assert match is not None
                start, end = match.span("value")
                mutant_sql = sql[:start] + legacy_66_hex + sql[end:]
                with self.assertRaisesRegex(AssertionError, re.escape(label)):
                    assert_contract_predicates(mutant_sql)

        fixture_value = re.compile(
            r'"contract_document_sha256"\s*:\s*'
            r"job_queue::owner_beta::simulation::APPROVED_CONTRACT_SHA256\b"
        )
        for fixture_path in (
            "crates/api-server/tests/common/mod.rs",
            "crates/job-queue/tests/queue_contract.rs",
        ):
            fixture_source = (ROOT / fixture_path).read_text(encoding="utf-8")
            self.assertRegex(
                fixture_source,
                fixture_value,
                f"{fixture_path} must use the exported approved contract hash",
            )

    def test_workspace_rustup_store_is_isolated_without_toolchain_override(self) -> None:
        _, ci = load_workflow("ci.yml")
        job = ci["jobs"]["workspace-tests"]
        self.assertNotIn("RUSTUP_HOME", job["env"])
        self.assertFalse(any("runner." in value for value in job["env"].values()))
        setup = [step for step in job["steps"]
                 if step.get("name") == "Prepare isolated Rust toolchain store"]
        self.assertEqual(len(setup), 1)
        self.assertEqual(job["steps"].index(setup[0]), 1)
        self.assertNotIn("if", setup[0])
        for env in [ci.get("env", {}), job["env"],
                    *(step.get("env", {}) for step in job["steps"])]:
            self.assertNotIn("RUSTUP_TOOLCHAIN", env)
            self.assertNotIn("RUSTUP_DIST_SERVER", env)
        self.assertNotIn("continue-on-error", job)
        commands = command_lines(job)
        self.assertIn("cargo test --workspace --locked --no-fail-fast --features kis-client/test-support", commands)
        self.assertIn("cargo test -p api-server --test http_owner_equity_v2_chart --locked", commands)
        for step in job["steps"]:
            if "continue-on-error" in step:
                self.assertIn(step.get("id"), {
                    "cargo-download-restore", "cargo-target-restore", "uv-restore",
                    "cargo-download-save", "cargo-target-save", "uv-save",
                })
            self.assertNotIn("RUSTUP_HOME", step.get("env", {}))

    def test_workspace_rustup_setup_creates_private_store_and_requires_runner_context(self) -> None:
        _, ci = load_workflow("ci.yml")
        script = next(step["run"] for step in ci["jobs"]["workspace-tests"]["steps"]
                      if step.get("name") == "Prepare isolated Rust toolchain store")
        with tempfile.TemporaryDirectory(prefix="rustup CI contract ") as root:
            env_path = Path(root) / "job-env"
            env = {"PATH": os.environ["PATH"], "RUNNER_TEMP": root,
                   "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1",
                   "GITHUB_ENV": str(env_path)}
            result = subprocess.run(["bash", "-c", script], env=env, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            key, value = env_path.read_text().strip().split("=", 1)
            self.assertEqual(key, "RUSTUP_HOME")
            store = Path(value)
            self.assertEqual(store.parent, Path(root))
            self.assertTrue(store.name.startswith("lagrange-workspace-rustup-123-1."))
            self.assertEqual(store.stat().st_mode & 0o777, 0o700)
            self.assertEqual(list(store.iterdir()), [])
            original = env_path.read_bytes()
            del env["RUNNER_TEMP"]
            result = subprocess.run(["bash", "-c", script], env=env, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(env_path.read_bytes(), original)

    def test_grant_inspection_postgres_is_a_required_policy_step(self) -> None:
        _, ci = load_workflow("ci.yml")
        steps = [step for step in ci["jobs"]["policy"]["steps"]
                 if step.get("name") == "Verify market-stream grant inspection on isolated PostgreSQL"]
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["run"],
            "sudo nice -n 10 /usr/bin/python3 -B scripts/ops/market-stream-grant-inspect-self-test.py")
        self.assertEqual(steps[0].get("if"), "${{ !cancelled() }}")
        self.assertNotIn("continue-on-error", steps[0])
        helper_steps = [step for step in ci["jobs"]["policy"]["steps"]
                        if step.get("name") == "Verify market-stream grant helper inspection boundaries"]
        self.assertEqual(len(helper_steps), 1)
        self.assertEqual(helper_steps[0]["run"],
                         "python -m unittest scripts.ops.test_market_stream_grant -v")
        self.assertNotIn("continue-on-error", helper_steps[0])
        required = ci["jobs"]["required"]
        self.assertIn("policy", required["needs"])
        names = [step.get("name") for step in ci["jobs"]["policy"]["steps"]]
        # The preceding transport fixture materializes this same pinned image;
        # the inspection fixture deliberately never pulls on its own.
        self.assertLess(names.index("Verify daily actual PostgreSQL control transport"),
                        names.index("Verify market-stream grant inspection on isolated PostgreSQL"))

    def test_daily_runner_status_bindings_are_a_required_policy_step(self) -> None:
        _, ci = load_workflow("ci.yml")
        steps = [step for step in ci["jobs"]["policy"]["steps"]
                 if step.get("name") == "Verify service-status binding for daily raw and action-supply modes"]
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["run"],
                         "python -m unittest discover -s scripts/ops -p 'test*service_status*.py' -v")
        self.assertNotIn("if", steps[0])
        self.assertNotIn("continue-on-error", steps[0])

    def test_fixed_base_copy_principals_are_a_required_policy_step(self) -> None:
        _, ci = load_workflow("ci.yml")
        steps = [step for step in ci["jobs"]["policy"]["steps"]
                 if step.get("name") == "Verify fixed historical base copies and real reader principals"]
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["run"], "sudo /usr/bin/python3 scripts/ops/owner-beta-daily-base-self-test.py")
        self.assertEqual(steps[0].get("if"), "${{ !cancelled() }}")
        self.assertNotIn("continue-on-error", steps[0])

    def test_wholeflow_docker_fixture_is_a_required_policy_step(self) -> None:
        _, ci = load_workflow("ci.yml")
        steps = [
            step for step in ci["jobs"]["policy"]["steps"]
            if step.get("name") == "Verify whole-flow actual Docker inherited volume boundaries"
        ]
        self.assertEqual(len(steps), 1)
        self.assertEqual(
            steps[0]["run"],
            "sudo /usr/bin/python3 scripts/ops/owner-beta-daily-wholeflow-docker-self-test.py",
        )
        self.assertEqual(steps[0].get("if"), "${{ !cancelled() }}")
        self.assertNotIn("continue-on-error", steps[0])

    def test_image_builder_fixture_is_a_required_policy_step(self) -> None:
        _, ci = load_workflow("ci.yml")
        steps = [
            step for step in ci["jobs"]["policy"]["steps"]
            if step.get("name") == "Verify complete image builder with synthetic Docker images"
        ]
        self.assertEqual(len(steps), 1)
        self.assertEqual(
            steps[0]["run"],
            "sudo env GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=safe.directory "
            'GIT_CONFIG_VALUE_0="$GITHUB_WORKSPACE" '
            "bash scripts/ops/build-production-images-self-test.sh",
        )
        self.assertEqual(steps[0].get("if"), "${{ !cancelled() }}")
        self.assertNotIn("continue-on-error", steps[0])

    def test_all_shell_scripts_are_checked_out_with_lf(self) -> None:
        attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
        self.assertIn("*.sh text eol=lf", attributes)

    def test_robustness_golden_files_are_portable_lf_artifacts(self) -> None:
        attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
        self.assertIn("tests/golden/robustness/**/*.json text eol=lf", attributes)

        golden_root = ROOT / "tests" / "golden" / "robustness"
        manifest = json.loads((golden_root / "golden-set.json").read_text("utf-8"))
        for artifact in manifest["artifacts"]:
            payload = (golden_root / artifact["path"]).read_bytes().replace(
                b"\r\n", b"\n"
            )
            actual = f"sha256:{hashlib.sha256(payload).hexdigest()}"
            self.assertEqual(actual, artifact["sha256"], artifact["id"])

    def test_triggers_have_no_schedule(self) -> None:
        _, ci = load_workflow("ci.yml")
        _, smoke = load_workflow("research-smoke.yml")
        self.assertEqual(set(ci["on"]), {"pull_request", "push", "workflow_dispatch", "workflow_call"})
        self.assertEqual(ci["on"]["workflow_call"], {})
        self.assertEqual(ci["on"]["pull_request"]["branches"], ["main", "release/*"])
        self.assertEqual(ci["on"]["pull_request"]["types"],
                         ["opened", "synchronize", "reopened", "edited"])
        self.assertEqual(ci["on"]["push"]["branches"], ["main", "release/*"])
        self.assertNotIn("create", ci["on"])
        assert_release_push_concurrency(ci)
        self.assertEqual(set(smoke["on"]), {"push", "workflow_dispatch"})
        self.assertEqual(smoke["on"]["push"]["branches"], ["main"])
        assert_push_concurrency(smoke, RESEARCH_SMOKE_PUSH_CONCURRENCY_GROUP, "false")
        _, dev = load_workflow(DEV_WORKFLOW)
        self.assertEqual(set(dev["on"]), {"workflow_dispatch"})
        _, develop = load_workflow("develop-ci.yml")
        self.assertEqual(set(develop["on"]), {"push", "pull_request", "workflow_dispatch"})
        self.assertEqual(develop["on"]["push"]["branches"], ["develop", "feature/**", "fix/**", "hotfix/**"])
        self.assertEqual(develop["on"]["pull_request"]["branches"], ["develop"])
        self.assertIn("edited", develop["on"]["pull_request"]["types"])
        self.assertEqual(set(develop["on"]["workflow_dispatch"]["inputs"]), {"compare_base"})
        self.assertEqual(develop["on"]["workflow_dispatch"]["inputs"]["compare_base"]["required"], "true")
        self.assertFalse(any("paths" in key for key in develop["on"]["pull_request"]))

    def test_ci_jobs_have_deleted_event_guards_without_weakening_required_gate(self) -> None:
        _, ci = load_workflow("ci.yml")
        assert_ci_deleted_event_guards(ci)

        required = ci["jobs"]["required"]
        self.assertIn("paper-image-integration", required["needs"])

        changed = copy.deepcopy(ci)
        changed["jobs"]["paper-image-integration"].pop("if")
        with self.assertRaisesRegex(AssertionError, "lacks its deleted-event guard"):
            assert_ci_deleted_event_guards(changed)

    def test_initial_release_push_must_be_reachable_from_fetched_develop(self) -> None:
        _, ci = load_workflow("ci.yml")
        assert_initial_release_validation(ci)
        policy_steps = ci["jobs"]["policy"]["steps"]
        checks = [step for step in policy_steps if step.get("name") == "Validate the initial release SHA against develop history"]
        self.assertEqual(len(checks), 1)
        check = checks[0]
        self.assertEqual(
            check["if"],
            "${{ github.event_name == 'push' && github.event.created == true && startsWith(github.ref, 'refs/heads/release/') }}",
        )
        self.assertIn("git fetch --no-tags --unshallow origin refs/heads/develop:refs/remotes/origin/develop", check["run"])
        self.assertIn('git merge-base --is-ancestor "$GITHUB_SHA" refs/remotes/origin/develop', check["run"])

        changed = copy.deepcopy(ci)
        next(step for step in changed["jobs"]["policy"]["steps"] if step.get("name") == checks[0]["name"])["if"] = "${{ github.event_name == 'push' }}"
        with self.assertRaisesRegex(AssertionError, "only the first release push"):
            assert_initial_release_validation(changed)

    def test_release_branch_pushes_and_prs_keep_full_ci_but_no_deploy_authority(self) -> None:
        _, ci = load_workflow("ci.yml")
        assert_release_version_validation(ci)
        self.assertEqual(ci["on"]["push"]["branches"], ["main", "release/*"])
        self.assertEqual(ci["on"]["pull_request"]["branches"], ["main", "release/*"])
        self.assertNotIn("create", ci["on"])
        self.assertNotIn("schedule", ci["on"])
        _, delivery = load_workflow("release-delivery.yml")
        self.assertEqual(set(delivery["on"]), {"workflow_dispatch"})

    def test_every_push_has_an_independent_concurrency_group(self) -> None:
        workflows = (
            ("ci.yml", CI_PUSH_CONCURRENCY_GROUP, "${{ github.event_name == 'pull_request' }}"),
            ("develop-ci.yml", DEVELOP_PUSH_CONCURRENCY_GROUP, "${{ github.event_name == 'pull_request' }}"),
            ("research-smoke.yml", RESEARCH_SMOKE_PUSH_CONCURRENCY_GROUP, "false"),
        )
        for name, expected_group, expected_cancel in workflows:
            with self.subTest(workflow=name):
                _, workflow = load_workflow(name)
                assert_push_concurrency(workflow, expected_group, expected_cancel)
                changed = copy.deepcopy(workflow)
                changed["concurrency"]["group"] = expected_group.replace("github.run_id", "github.ref")
                with self.assertRaisesRegex(AssertionError, "unique concurrency group"):
                    assert_push_concurrency(changed, expected_group, expected_cancel)

    def test_develop_workflow_is_narrow_and_reuses_ci_without_secrets(self) -> None:
        _, workflow = load_workflow("develop-ci.yml")
        jobs = workflow["jobs"]
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        self.assertEqual(workflow["on"]["push"]["branches"], ["develop", "feature/**", "fix/**", "hotfix/**"])
        self.assertNotIn("paths", workflow["on"]["pull_request"])
        self.assertEqual(
            jobs["develop-required"]["name"],
            "${{ github.event_name == 'push' && 'develop-pr-inactive' || 'develop-required' }}",
        )
        self.assertEqual(
            jobs["develop-required"]["if"],
            "${{ always() && github.event_name != 'push' && github.event.deleted != true }}",
        )
        self.assertEqual(set(jobs["develop-required"]["needs"]),
                         {"classify", "docs", "web", "python", "rust", "full-ci"})
        self.assertEqual(jobs["full-ci"]["uses"], "./.github/workflows/ci.yml")
        self.assertEqual(jobs["classify"]["if"], "${{ github.event.deleted != true }}")
        self.assertEqual(jobs["full-ci"]["if"], "${{ needs.classify.outputs.full == 'true' }}")
        self.assertEqual(jobs["full-ci"]["permissions"], {"contents": "read"})
        self.assertNotIn("secrets", jobs["full-ci"])
        self.assertEqual(
            jobs["branch-push-required"]["name"],
            "${{ github.event_name == 'push' && github.event.deleted != true && 'branch-push-required' || 'branch-push-inactive' }}",
        )
        self.assertEqual(
            jobs["branch-push-required"]["if"],
            "${{ always() && github.event_name == 'push' && github.event.deleted != true }}",
        )
        self.assertIn("branch-push-required", jobs["branch-push-required"]["steps"][-1]["run"])
        self.assertNotIn("secrets.", (ROOT / ".github/workflows/develop-ci.yml").read_text(encoding="utf-8"))
        self.assertNotIn("paths-ignore", (ROOT / ".github/workflows/develop-ci.yml").read_text(encoding="utf-8"))

        for job_id, profile in (("docs", "docs"), ("web", "web"), ("python", "python"), ("rust", "rust")):
            self.assertEqual(jobs[job_id]["if"], f"${{{{ needs.classify.outputs.select_{profile} == 'true' }}}}")
            checkout = next(step for step in jobs[job_id]["steps"] if step.get("uses", "").startswith("actions/checkout@"))
            self.assertEqual(checkout["with"]["ref"], "${{ github.sha }}")
        self.assertEqual(set(jobs["classify"]["outputs"]),
                         {"full", "baseline_sha", "policy_sha", "select_docs", "select_web", "select_python", "select_rust"})
        self.assertIn("EVENT_SHA", jobs["classify"]["steps"][1]["env"])
        self.assertIn("PULL_REQUEST_BASE_SHA", jobs["classify"]["steps"][1]["env"])
        self.assertIn('git show "$POLICY_SHA:scripts/ci/develop_ci.py"', jobs["classify"]["steps"][1]["run"])
        self.assertIn('POLICY_SHA="$PULL_REQUEST_BASE_SHA"', jobs["classify"]["steps"][1]["run"])
        self.assertIn('POLICY_SHA="$EVENT_SHA"', jobs["classify"]["steps"][1]["run"])
        classify_checkout = next(step for step in jobs["classify"]["steps"] if step.get("uses", "").startswith("actions/checkout@"))
        self.assertEqual(classify_checkout["with"]["fetch-depth"], "0")
        for job_id in ("docs", "python"):
            self.assertIn("needs.classify.outputs.baseline_sha", jobs[job_id]["env"]["COMPARE_BASE"])

        docs_commands = command_lines(jobs["docs"])
        self.assertIn("python -m pip install --disable-pip-version-check --no-cache-dir markdown-it-py==3.0.0 mdurl==0.1.2", docs_commands)
        web_commands = command_lines(jobs["web"])
        self.assertIn("npx playwright install --with-deps chromium", web_commands)
        mirror_step = next(step for step in jobs["web"]["steps"] if step.get("name") == "Install Chromium for browser-backed Vitest cases")
        self.assertEqual(mirror_step["working-directory"], "apps/web")
        self.assertTrue(any("configure_ubuntu_apt_mirrors.py" in line for line in mirror_step["run"].splitlines()))
        self.assertIn("npm run build --workspace @lagrange/web", web_commands)
        python_commands = command_lines(jobs["python"])
        self.assertIn("uv run --project nt pytest -q", python_commands)
        self.assertIn('python3 -B scripts/ci/develop_ci.py check-python --workspace "$GITHUB_WORKSPACE"', python_commands)
        rust_commands = command_lines(jobs["rust"])
        self.assertIn("cargo +1.97.1 fmt --package domain -- --check", rust_commands)
        self.assertIn("cargo +1.97.1 clippy --locked --package domain --tests -- -D warnings", rust_commands)
        self.assertIn("cargo +1.97.1 test --locked --package domain", rust_commands)
        self.assertEqual(jobs["branch-push-required"]["steps"][-1]["run"],
                         'python3 -B "$RUNNER_TEMP/develop_ci.py" aggregate --check-name branch-push-required')
        self.assertEqual(jobs["develop-required"]["steps"][-1]["run"],
                         'python3 -B "$RUNNER_TEMP/develop_ci.py" aggregate')
        self.assertFalse(any("actions/cache/" in use for use in action_uses(workflow)))
        for job_id, job in jobs.items():
            if job_id != "full-ci":
                self.assertNotIn("permissions", job)

        _, ci = load_workflow("ci.yml")
        self.assertEqual(ci["concurrency"]["group"].split("-")[0], "ci")
        self.assertEqual(workflow["concurrency"]["group"].split("-")[0], "develop")
        policy = ci["jobs"]["policy"]
        install = next(step["run"] for step in policy["steps"] if step.get("run", "").startswith("python -m pip install"))
        self.assertIn("markdown-it-py==3.0.0", install)
        self.assertIn("mdurl==0.1.2", install)
        self.assertIn("scripts.ci.test_develop_ci", "\n".join(command_lines(policy)))

    def test_actions_permissions_timeouts_and_storage_policy(self) -> None:
        for name in ("ci.yml", "research-smoke.yml", DEV_WORKFLOW, "develop-ci.yml"):
            path, workflow = load_workflow(name)
            self.assertEqual(workflow["permissions"], {"contents": "read"})
            for use in action_uses(workflow):
                self.assertRegex(use, SHA_ACTION)
                self.assertIn(use, {
                    "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
                    "actions/setup-node@2028fbc5c25fe9cf00d9f06a71cc4710d4507903",
                    "actions/setup-python@5fda3b95a4ea91299a34e894583c3862153e4b97",
                    R4_UPLOAD_ACTION,
                    PAPER_D1_CACHE_DOWNLOAD,
                    f"actions/cache/restore@{CACHE_SHA}", f"actions/cache/save@{CACHE_SHA}",
                })
            for job_name, job in workflow["jobs"].items():
                if "uses" in job:
                    self.assertEqual(job["uses"], "./.github/workflows/ci.yml")
                    self.assertEqual(job["permissions"], {"contents": "read"})
                    self.assertNotIn("secrets", job)
                    continue
                expected_runner = (
                    "ubuntu-24.04"
                    if (name == "ci.yml" and job_name in {
                        "postgres-integration-validation", "paper-image-integration",
                        "paper-lifecycle-fast", "paper-root-preflight",
                        PAPER_D1_CACHE_JOB,
                    }) or (name == DEV_WORKFLOW and job_name in {"build-images", "run-fixture"})
                    else "ubuntu-latest"
                )
                self.assertEqual(job["runs-on"], expected_runner)
                self.assertIn("timeout-minutes", job)
                for step in job.get("steps", []):
                    if step.get("uses", "").startswith("actions/checkout@"):
                        self.assertEqual(
                            step.get("with", {}).get("persist-credentials"), "false"
                        )
            text = path.read_text(encoding="utf-8").lower()
            self.assertNotIn("target/", text)
            self.assertNotIn("pull_request_target", text)
            self.assertNotIn("secrets.", text)
            self.assertNotRegex(text, r"steps\.[a-z-]+-save\.outputs")
            assert_artifact_upload_policy(name, workflow)
            assert_cache_policy(workflow, name)

    def test_r4_verification_job_is_opt_in_and_source_only(self) -> None:
        _, workflow = load_workflow("ci.yml")
        assert_r4_verification_job(workflow)
        assert_artifact_upload_policy("ci.yml", workflow)

        script = (ROOT / "scripts/ci/build-r4-verification.sh").read_text(
            encoding="utf-8"
        )
        self.assertIn("set -euo pipefail", script)
        self.assertIn(
            "apk add --no-cache build-base musl-dev pkgconf openssl-dev postgresql-dev python3",
            script,
        )
        self.assertIn(
            "rust:1.97.1-alpine@sha256:3c38f3f82c2f3d73da3b38e18d279393a04cb43ddded0e35088a8c3324d40900",
            script,
        )
        self.assertIn('target=/source,readonly', script)
        self.assertIn('target=/out', script)
        self.assertIn("CARGO_BUILD_JOBS=2", script)
        self.assertIn("CARGO_TARGET_DIR=/out/cargo-target", script)
        self.assertIn("CARGO_INCREMENTAL=0", script)
        cargo_commands = [
            line.strip() for line in script.splitlines() if line.strip().startswith("cargo ")
        ]
        self.assertEqual(
            cargo_commands,
            [
                "cargo fmt --all --check",
                "cargo clippy --locked --release -p job-queue --example verify_approved_simulation -- -D warnings",
                "cargo test --locked --release -p job-queue --example verify_approved_simulation -- \\",
                "cargo clippy --locked --release -p job-queue --bin owner-beta-simulation-runner -- -D warnings",
                "cargo test --locked --release -p job-queue --lib owner_beta::simulation_execution::child::tests -- \\",
                "cargo test --locked --release -p job-queue --lib owner_beta::simulation_execution::provenance::tests -- \\",
                "cargo test --locked --release -p job-queue --lib owner_beta::simulation_execution::runner::tests -- \\",
                "cargo test --locked --release -p job-queue --lib owner_beta::simulation_execution::process_ -- \\",
                "cargo test --locked --release -p job-queue --bin owner-beta-simulation-runner -- \\",
                "cargo test --locked --release -p job-queue --test owner_beta_simulation_process -- \\",
                "cargo build --locked --release -p job-queue --example verify_approved_simulation",
                "cargo build --locked --release -p job-queue --bin owner-beta-simulation-runner",
                "cargo clippy --locked --release -p api-server --example verify_approved_simulation_connection -- -D warnings",
                "cargo test --locked --release -p api-server --example verify_approved_simulation_connection -- --nocapture --test-threads=1 \\",
                "cargo build --locked --release -p api-server --example verify_approved_simulation_connection",
            ],
        )
        for marker in (
            "rustc --version",
            "rustc -vV",
            "R4_VERIFICATION_GIT_COMMIT",
            "R4_VERIFICATION_TOOLCHAIN",
            "R4_VERIFICATION_TARGET",
            "R4_VERIFICATION_PROFILE=release",
            "R4_SIMULATION_BUILD_GIT_COMMIT",
            "R4_SIMULATION_BUILD_TOOLCHAIN",
            "R4_SIMULATION_BUILD_TARGET",
            "R4_SIMULATION_BUILD_PROFILE",
            "R4_SIMULATION_BUILD_WORKFLOW_RUN_ID",
            "R4_SIMULATION_BUILD_WORKFLOW_RUN_ATTEMPT",
            "R4_CONNECTION_PROOF_BUILD_GIT_COMMIT",
            "R4_CONNECTION_PROOF_BUILD_TOOLCHAIN",
            "R4_CONNECTION_PROOF_BUILD_TARGET",
            "R4_CONNECTION_PROOF_BUILD_PROFILE",
            "R4_CONNECTION_PROOF_BUILD_WORKFLOW_RUN_ID",
            "R4_CONNECTION_PROOF_BUILD_WORKFLOW_RUN_ATTEMPT",
            "readelf -l",
            "/out/delivery/verify_approved_simulation",
            "/out/delivery/owner-beta-simulation-runner",
            'simulation_provenance_path = delivery_dir / "simulation-runner-provenance.json"',
            '"owner-beta-simulation-build-v1"',
            '"owner-beta-simulation-connection-proof-build-v1"',
            'delivery_dir / "provenance.json"',
            "source_example_sha256",
            "source_cargo_lock_sha256",
            "source_job_queue_manifest_sha256",
            "simulation_source_paths",
            "simulation-source-hashes-before.tsv",
            "simulation-source-hashes-after.tsv",
            "R4_SOURCE_TEST_LOG:PASS",
            "/out/test-logs/",
            "verify-rust-test-log.py",
            "proof-source-inventory.py",
            "proof-source-paths-before.txt",
            "proof-source-paths-after.txt",
            "proof-source-hashes-before.tsv",
            "proof-source-hashes-after.tsv",
            "proof-build-metadata.txt",
            "proof-delivery",
            "R4_CONNECTION_PROOF_SOURCE_INVENTORY_BEGIN",
            "R4_CONNECTION_PROOF_RECEIPT_BEGIN",
            "R4_CONNECTION_PROOF_TEST_LOG:PASS",
            "R4_CONNECTION_PROOF_RECEIPT:PASS",
            "connection-proof-provenance.json",
            "proof_cli_rejects_missing_duplicate_unknown_and_nonisolated_options",
            "proof_receipts_bind_origin_compile_and_binaries",
            "proof_scratch_guard_requires_socket_nonce_and_empty_cluster",
            "proof_control_files_are_private_closed_and_no_overwrite",
            "proof_pair_rejects_mixed_binding_and_truncated_content",
            "proof_role_url_preserves_unix_socket_query",
            "GITHUB_RUN_ID",
            "GITHUB_RUN_ATTEMPT",
            "chmod 644 /out/build-metadata.txt /out/rustc-version.txt /out/rustc-vV.txt",
        ):
            self.assertIn(marker, script)
        for test_name in (
            "fixture_process_escalates_reaps_leader_and_leaves_no_live_group_member",
            "provenance_accepts_matching_receipt_compile_and_executable",
            "runner_runtime_boundary_is_linux_only",
            "ctrl_c_and_sigterm_request_the_same_cooperative_shutdown",
            "owner_beta_simulation_child_rejects_untrusted_startup_before_request_processing",
        ):
            self.assertIn(test_name, script)
        self.assertNotIn("/out/delivery/test-logs", script)
        self.assertIn(
            "expected_delivery_entries=$'owner-beta-simulation-runner\\nprovenance.json\\nsimulation-runner-provenance.json\\nverify_approved_simulation'",
            script,
        )
        self.assertNotIn("/var/run/docker.sock", script)
        self.assertNotIn("--secret", script)
        self.assertNotIn("&&", script)
        self.assertNotIn("actions/download-artifact", script)
        for forbidden in ("--workspace", "DATABASE_URL", "uv ", "phase0"):
            self.assertNotIn(forbidden, script)

    def test_r4_compiler_identity_accepts_matching_short_and_full_commit(self) -> None:
        script = (ROOT / "scripts/ci/build-r4-verification.sh").read_text()
        start = script.index('rustc_version="$(rustc --version)"')
        end = script.index('case "${R4_VERIFICATION_GIT_COMMIT:-}"', start)
        identity = script[start:end]
        full_commit = "8bab26f4f" + "a" * 31
        stub = "rustc() { if [ \"$1\" = --version ]; then printf '%s\\n' \"$R4_TEST_VERSION\"; else printf '%s\\n' \"$R4_TEST_VERBOSE\"; fi; }\n"
        verbose = f"release: 1.97.1\ncommit-hash: {full_commit}\nhost: x86_64-unknown-linux-musl"
        for version, expected_code in (
            ("rustc 1.97.1 (8bab26f4f 2026-07-14)", 0),
            ("rustc 1.97.1 (000000000 2026-07-14)", 2),
            ("rustc 1.97.0 (8bab26f4f 2026-07-14)", 2),
        ):
            with self.subTest(version=version):
                result = subprocess.run(
                    ["sh", "-eu", "-c", stub + identity], capture_output=True,
                    env={"PATH": os.defpath, "R4_TEST_VERSION": version, "R4_TEST_VERBOSE": verbose},
                    timeout=5, check=False,
                )
                self.assertEqual(result.returncode, expected_code, result.stderr)

    def test_r4_rust_test_log_parser_requires_each_successful_named_case(self) -> None:
        script = (ROOT / "scripts/ci/build-r4-verification.sh").read_text(
            encoding="utf-8"
        )
        start_marker = "# R4_SOURCE_TEST_LOG_PARSER_BEGIN\n"
        end_marker = "\nPYTHON\n# R4_SOURCE_TEST_LOG_PARSER_END"
        start = script.index("<<'PYTHON'\n", script.index(start_marker)) + len(
            "<<'PYTHON'\n"
        )
        end = script.index(end_marker, start)
        parser_source = script[start:end] + "\n"
        expected = ("first_case", "second_case")
        passing_log = "\n".join(
            (
                "running 2 tests",
                "test owner_beta::simulation_execution::child::tests::first_case ... ok",
                "test child::tests::second_case ... ok",
                "test result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 9 filtered out; finished in 0.00s",
            )
        )
        failing_logs = {
            "zero": "running 0 tests\ntest result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s",
            "missing": "running 1 test\ntest tests::first_case ... ok\ntest result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 1 filtered out; finished in 0.00s",
            "duplicate": "running 2 tests\ntest tests::first_case ... ok\ntest tests::first_case ... ok\ntest result: ok. 2 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s",
            "failed": "running 2 tests\ntest tests::first_case ... ok\ntest tests::second_case ... FAILED\ntest result: FAILED. 1 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s",
            "ignored": "running 2 tests\ntest tests::first_case ... ok\ntest tests::second_case ... ignored\ntest result: ok. 1 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.00s",
            "skip": "SKIP: source-only lane was skipped\n" + passing_log,
        }
        with tempfile.TemporaryDirectory() as temporary:
            parser_path = Path(temporary) / "verify-rust-test-log.py"
            log_path = Path(temporary) / "test.log"
            parser_path.write_text(parser_source, encoding="utf-8")

            def invoke(contents: str, names: tuple[str, ...] = expected) -> subprocess.CompletedProcess:
                log_path.write_text(contents, encoding="utf-8")
                return subprocess.run(
                    [sys.executable, str(parser_path), str(log_path), "fixture", *names],
                    capture_output=True,
                    text=True,
                    env={"PATH": os.defpath},
                    timeout=5,
                    check=False,
                )

            accepted = invoke(passing_log)
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            self.assertIn("R4_SOURCE_TEST_LOG:PASS:fixture:2", accepted.stdout)
            for label, contents in failing_logs.items():
                with self.subTest(case=label):
                    rejected = invoke(contents)
                    self.assertNotEqual(rejected.returncode, 0)

    def test_r4_v2_hosted_inventories_match_sources_and_preserve_v1(self) -> None:
        validate = (ROOT / "deploy/db/integration-validation/validate.sh").read_text(
            encoding="utf-8"
        )
        start_marker = "# R4_SIMULATION_RUN_DB_TEST_BEGIN\n"
        end_marker = "\n# R4_SIMULATION_RUN_DB_TEST_END"
        start = validate.index(start_marker) + len(start_marker)
        end = validate.index(end_marker, start)
        run_db_test = validate[start:end]

        def registered_names(label: str) -> tuple[str, ...]:
            match = re.search(
                rf"(?ms)^\s*{re.escape(label)}\)\s*expected_names=\((.*?)\)\s*;;",
                run_db_test,
            )
            self.assertIsNotNone(match, f"missing frozen test inventory for {label}")
            assert match is not None
            return tuple(match.group(1).split())

        def rust_test_names(relative_path: str) -> tuple[str, ...]:
            source = (ROOT / relative_path).read_text(encoding="utf-8")
            return tuple(
                re.findall(
                    r"(?m)^\s*#\[(?:tokio::)?test\]\s*(?:async\s+)?fn\s+"
                    r"([A-Za-z_][A-Za-z0-9_]*)\s*\(",
                    source,
                )
            )

        calls = re.findall(
            r"(?m)^run_db_test ([A-Za-z0-9_-]+) '([^']+)'$", validate
        )
        call_map = dict(calls)
        expected_last_labels = (
            "jobqueue-owner-beta-simulation-execution",
            "api-owner-beta-simulation-replay",
            "api-owner-beta-simulations",
            *(label for label, _, _, _ in R4_V2_DB_TESTS),
        )
        self.assertEqual(tuple(label for label, _ in calls[-6:]), expected_last_labels)

        for label, target, source_path, expected_names in R4_V2_DB_TESTS:
            with self.subTest(target=label):
                self.assertEqual(call_map.get(label), target)
                self.assertEqual(rust_test_names(source_path), expected_names)
                self.assertEqual(registered_names(label), expected_names)

        for label, expected_names in R4_V1_SIMULATION_TESTS.items():
            with self.subTest(v1_target=label):
                self.assertEqual(registered_names(label), expected_names)

        child_source = (
            ROOT / "crates/job-queue/src/owner_beta/simulation_execution/child.rs"
        ).read_text(encoding="utf-8")
        child_names = tuple(
            re.findall(
                r"(?m)^\s*#\[test\]\s*fn\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(",
                child_source,
            )
        )
        self.assertEqual(child_names, R4_CHILD_TESTS)

        build = (ROOT / "scripts/ci/build-r4-verification.sh").read_text(
            encoding="utf-8"
        )
        child_command = (
            "python3 /out/verify-rust-test-log.py "
            "/out/test-logs/simulation-child.log simulation-child"
        )
        child_start = build.index(child_command)
        child_start = build.index("\n", child_start) + 1
        provenance_command = (
            "\ncargo test --locked --release -p job-queue --lib "
            "owner_beta::simulation_execution::provenance::tests"
        )
        child_end = build.index(provenance_command, child_start)
        registered_child_names = []
        for line in build[child_start:child_end].splitlines():
            name = line.strip()
            if name.endswith("\\"):
                name = name[:-1].strip()
            if name:
                registered_child_names.append(name)
        self.assertEqual(tuple(registered_child_names), R4_CHILD_TESTS)
        self.assertEqual(
            tuple(name for name in registered_child_names if name != R4_CHILD_TESTS[1]),
            R4_CHILD_PREVIOUS_TESTS,
        )

        static_check = (
            ROOT / "deploy/db/integration-validation/static-check.sh"
        ).read_text(encoding="utf-8")
        for label, target, _, names in R4_V2_DB_TESTS:
            self.assertIn(f"run_db_test {label} '{target}'", static_check)
            for name in names:
                self.assertIn(f"'{name}'", static_check)

    def test_r4_process_integration_inventories_match_actual_sources(self) -> None:
        build = (ROOT / "scripts/ci/build-r4-verification.sh").read_text(encoding="utf-8")
        execution = ROOT / "crates/job-queue/src/owner_beta/simulation_execution"
        pattern = r"(?m)^\s*#\[(?:tokio::)?test(?:\([^\]]*\))?\]\s*(?:async\s+)?fn\s+(\w+)\s*\("

        def source_names(path: Path) -> tuple[str, ...]:
            source = path.read_text(encoding="utf-8")
            matches = tuple(re.finditer(pattern, source))
            self.assertEqual(len(matches), len(re.findall(r"#\[(?:tokio::)?test(?:\([^\]]*\))?\]", source)))
            # The frozen R4 binary runs on Linux without the disposable-PG
            # feature. Its gated observer test is checked in the DB lane.
            return tuple(
                match.group(1)
                for match in matches
                if source[:match.start()].splitlines()[-1].strip()
                not in {
                    '#[cfg(not(target_os = "linux"))]',
                    '#[cfg(feature = "r4-pg-observer-tests")]',
                }
            )

        def registered(lane: str) -> tuple[str, ...]:
            marker = f"python3 /out/verify-rust-test-log.py /out/test-logs/{lane}.log {lane}"
            self.assertEqual(build.count(marker), 1)
            lines = build[build.index(marker):].splitlines()
            result = []
            for line in lines[1:]:
                continuation = line.endswith("\\")
                result.append(line.removesuffix("\\").strip())
                if not continuation:
                    break
            self.assertTrue(result)
            self.assertEqual(len(result), len(set(result)))
            return tuple(result)

        modules = re.findall(r"(?m)^mod (process_\w+);$", (execution / "mod.rs").read_text())
        expected = []
        for module in modules:
            sources = [execution / f"{module}.rs"]
            nested = execution / module / "tests.rs"
            if nested.is_file():
                sources.append(nested)
            for source in sources:
                expected.extend(f"owner_beta::simulation_execution::{module}::tests::{name}"
                                for name in source_names(source))
        self.assertTrue(expected)
        def flatten_nested_test_module(name: str) -> str:
            parts = name.split("::")
            if len(parts) == 5:
                return name
            self.assertEqual(len(parts), 6)
            module, nested_module = parts[2], parts[4]
            self.assertIn(module, modules)
            nested_source = (execution / module / "tests.rs").read_text(encoding="utf-8")
            self.assertRegex(nested_source, rf"(?m)^\s*mod {re.escape(nested_module)}\s*\{{")
            return "::".join((*parts[:4], parts[5]))

        self.assertEqual(
            tuple(flatten_nested_test_module(name) for name in registered("simulation-process-integration")),
            tuple(expected),
        )
        self.assertEqual(registered("simulation-runner"), source_names(execution / "runner.rs"))
        self.assertEqual(registered("simulation-runner-cli"),
                         source_names(ROOT / "crates/job-queue/src/bin/owner-beta-simulation-runner.rs"))
        self.assertEqual(registered("simulation-process"),
                         source_names(ROOT / "crates/job-queue/tests/owner_beta_simulation_process.rs"))
        self.assertEqual(R4_V1_SIMULATION_TESTS["jobqueue-owner-beta-simulation-execution"],
                         source_names(ROOT / "crates/job-queue/tests/owner_beta_simulation_execution.rs"))

    def test_r4_operations_suites_are_called_by_existing_hosted_harness(self) -> None:
        _, workflow = load_workflow("ci.yml")
        calls = [line for job in workflow["jobs"].values() for line in command_lines(job)]
        self.assertIn("sudo bash scripts/ops/production-ops-self-test.sh", calls)
        harness = (ROOT / "scripts/ops/production-ops-self-test.sh").read_text(encoding="utf-8")
        for name in ("test_owner_beta_simulation_operations.py", "test_owner_beta_simulation_backup.py"):
            with self.subTest(suite=name):
                command = f'python3 -B "$ops/{name}"'
                self.assertEqual(harness.splitlines().count(command), 1)

    def test_r4_v2_db_harness_accepts_only_exact_success_rows(self) -> None:
        validate = (ROOT / "deploy/db/integration-validation/validate.sh").read_text(
            encoding="utf-8"
        )
        start_marker = "# R4_SIMULATION_RUN_DB_TEST_BEGIN\n"
        end_marker = "\n# R4_SIMULATION_RUN_DB_TEST_END"
        start = validate.index(start_marker) + len(start_marker)
        end = validate.index(end_marker, start)
        run_db_test = validate[start:end]
        runner = r"""set -euo pipefail
root=$REPO_ROOT
workdir=$FAKE_WORKDIR
test_database_url='fixture://not-used'
tests_run=''
db_test_results=()
r4_simulation_test_commands=()
r4_simulation_expected_rows=()
r4_simulation_named_rows=()
append_csv() {
  if [ -n "$1" ]; then printf '%s,%s' "$1" "$2"; else printf '%s' "$2"; fi
}
record_log() { :; }
fail() { printf 'TEST_FAIL:%s\n' "$*" >&2; exit 1; }
""" + run_db_test + r"""
run_db_test "$TEST_LABEL" "$TEST_TARGET"
for row in "${r4_simulation_test_commands[@]}"; do printf 'EVIDENCE_COMMAND\t%s\n' "$row"; done
for row in "${r4_simulation_expected_rows[@]}"; do printf 'EVIDENCE_EXPECTED\t%s\n' "$row"; done
for row in "${r4_simulation_named_rows[@]}"; do printf 'EVIDENCE_NAMED\t%s\n' "$row"; done
printf 'EVIDENCE_TESTS\t%s\n' "$tests_run"
"""

        with tempfile.TemporaryDirectory() as temporary:
            temporary_path = Path(temporary)
            bin_path = temporary_path / "bin"
            bin_path.mkdir()
            cargo_stub = bin_path / "cargo"
            cargo_stub.write_text(
                "#!/bin/sh\ncat \"$FAKE_CARGO_LOG\"\nexit \"$FAKE_CARGO_EXIT\"\n",
                encoding="utf-8",
            )
            cargo_stub.chmod(0o700)
            log_path = temporary_path / "fake-cargo.log"
            workdir = temporary_path / "work"
            workdir.mkdir()

            def invoke(
                label: str,
                target: str,
                contents: str,
                cargo_exit: int = 0,
            ) -> subprocess.CompletedProcess[str]:
                log_path.write_text(contents, encoding="utf-8")
                environment = {
                    "PATH": f"{bin_path}{os.pathsep}{os.defpath}",
                    "REPO_ROOT": str(ROOT),
                    "FAKE_WORKDIR": str(workdir),
                    "FAKE_CARGO_LOG": str(log_path),
                    "FAKE_CARGO_EXIT": str(cargo_exit),
                    "TEST_LABEL": label,
                    "TEST_TARGET": target,
                }
                return subprocess.run(
                    ["bash", "-c", runner],
                    capture_output=True,
                    text=True,
                    env=environment,
                    timeout=5,
                    check=False,
                )

            def lines_for(names: tuple[str, ...]) -> list[str]:
                return [f"test {name} ... ok" for name in names]

            for label, target, _, names in R4_V2_DB_TESTS:
                passing_rows = lines_for(names)
                accepted = invoke(label, target, "\n".join(passing_rows) + "\n")
                with self.subTest(target=label, case="all expected rows"):
                    self.assertEqual(accepted.returncode, 0, accepted.stderr)
                    self.assertIn(
                        f"PG_DB_TEST_EXIT:{label}:0:SKIP_false", accepted.stdout
                    )
                    for name in names:
                        self.assertEqual(
                            accepted.stdout.count(f"PG_DB_TEST_ROW:{label}:{name}:ok"),
                            1,
                        )
                    evidence = {}
                    for line in accepted.stdout.splitlines():
                        if line.startswith("EVIDENCE_"):
                            key, value = line.split("\t", 1)
                            evidence.setdefault(key, []).append(value)
                    self.assertEqual(
                        evidence["EVIDENCE_COMMAND"],
                        [f"{label}:cargo test --locked {target} -- --nocapture"],
                    )
                    self.assertEqual(
                        evidence["EVIDENCE_EXPECTED"],
                        [f"{label}:{name}" for name in names],
                    )
                    self.assertEqual(
                        evidence["EVIDENCE_NAMED"],
                        [f"{label}:{name}:ok" for name in names],
                    )
                    self.assertEqual(evidence["EVIDENCE_TESTS"], [label])

                duplicate_rows = passing_rows + [passing_rows[0]]
                extra_rows = passing_rows + ["test unexpected_extra_case ... ok"]
                ignored_rows = passing_rows.copy()
                ignored_rows[0] = ignored_rows[0].removesuffix("ok") + "ignored"
                failed_rows = passing_rows.copy()
                failed_rows[0] = failed_rows[0].removesuffix("ok") + "FAILED"
                rejected_cases = {
                    "missing": "\n".join(passing_rows[1:]) + "\n",
                    "duplicate": "\n".join(duplicate_rows) + "\n",
                    "extra": "\n".join(extra_rows) + "\n",
                    "ignored": "\n".join(ignored_rows) + "\n",
                    "FAILED": "\n".join(failed_rows) + "\n",
                    "SKIP": "SKIP: offline fixture\n" + "\n".join(passing_rows) + "\n",
                    "nonzero": "\n".join(passing_rows) + "\n",
                }
                for case, contents in rejected_cases.items():
                    result = invoke(
                        label,
                        target,
                        contents,
                        cargo_exit=9 if case == "nonzero" else 0,
                    )
                    with self.subTest(target=label, case=case):
                        self.assertNotEqual(result.returncode, 0, result.stdout)
                        self.assertIn("TEST_FAIL:", result.stderr)

    def test_architecture_artifact_rejects_scope_paths_and_renderer_changes(self) -> None:
        _, baseline = load_workflow("ci.yml")
        assert_artifact_upload_policy("ci.yml", baseline)
        changes = (
            ("if", "success()"),
            ("uses", "actions/upload-artifact@" + "0" * 40),
            ("name", "other artifact"),
            ("env", {"INPUT": "provider-data"}),
        )
        for field, value in changes:
            changed = copy.deepcopy(baseline)
            step = next(step for step in changed["jobs"]["web"]["steps"]
                        if step.get("name") == "Upload architecture render outputs")
            step[field] = value
            with self.subTest(field=field), self.assertRaises(AssertionError):
                assert_artifact_upload_policy("ci.yml", changed)
        for field, value in (
            ("name", "r5-architecture-unbound"),
            ("path", "${{ runner.temp }}/**"),
            ("path", "${{ runner.temp }}/r5-architecture-output/*.log"),
            ("path", "${{ runner.temp }}/r5-architecture-output/\nprovider-data"),
            ("if-no-files-found", "ignore"),
            ("retention-days", "30"),
        ):
            changed = copy.deepcopy(baseline)
            step = next(step for step in changed["jobs"]["web"]["steps"]
                        if step.get("name") == "Upload architecture render outputs")
            step["with"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(AssertionError):
                assert_artifact_upload_policy("ci.yml", changed)
        for field, value in (("run", "echo rendered"), ("timeout-minutes", "6")):
            changed = copy.deepcopy(baseline)
            step = next(step for step in changed["jobs"]["web"]["steps"]
                        if step.get("name") == "Render architecture diagrams locally in the hosted VM")
            step[field] = value
            with self.subTest(renderer=field), self.assertRaises(AssertionError):
                assert_artifact_upload_policy("ci.yml", changed)
        changed = copy.deepcopy(baseline)
        steps = changed["jobs"]["web"]["steps"]
        index = next(i for i, step in enumerate(steps)
                     if step.get("name") == "Upload architecture render outputs")
        changed["jobs"]["policy"]["steps"].append(steps.pop(index))
        with self.assertRaises(AssertionError):
            assert_artifact_upload_policy("ci.yml", changed)

    def test_r4_artifact_rejects_extra_data_log_and_wildcard_inputs(self) -> None:
        _, baseline = load_workflow("ci.yml")
        extra_paths = (
            "${{ runner.temp }}/r4-verification-build/delivery/build.log",
            "${{ runner.temp }}/r4-verification-build/delivery/provider-data.json",
            "${{ runner.temp }}/r4-verification-build/delivery/target/release/**",
            "${{ runner.temp }}/r4-verification-build/delivery/*.log",
        )
        for extra_path in extra_paths:
            changed = copy.deepcopy(baseline)
            changed["jobs"][R4_VERIFICATION_JOB]["steps"][-2]["with"]["path"] += (
                "\n" + extra_path
            )
            with self.subTest(path=extra_path), self.assertRaisesRegex(
                AssertionError, "original R4 artifact"
            ):
                assert_artifact_upload_policy("ci.yml", changed)

    def test_r4_proof_artifact_rejects_scope_and_order_changes(self) -> None:
        _, baseline = load_workflow("ci.yml")

        changed = copy.deepcopy(baseline)
        changed["jobs"][R4_VERIFICATION_JOB]["steps"][-1]["with"]["path"] += (
            "\n${{ runner.temp }}/r4-verification-build/proof-delivery/*.json"
        )
        with self.assertRaisesRegex(AssertionError, "proof artifact name, fixed delivery paths"):
            assert_artifact_upload_policy("ci.yml", changed)

        changed = copy.deepcopy(baseline)
        changed["jobs"][R4_VERIFICATION_JOB]["steps"][-1]["with"]["name"] = "wrong-proof-name"
        with self.assertRaisesRegex(AssertionError, "proof artifact name, fixed delivery paths"):
            assert_artifact_upload_policy("ci.yml", changed)

        changed = copy.deepcopy(baseline)
        changed["jobs"][R4_VERIFICATION_JOB]["steps"][-1].pop("if")
        with self.assertRaisesRegex(AssertionError, "proof artifact upload must run only"):
            assert_artifact_upload_policy("ci.yml", changed)

        changed = copy.deepcopy(baseline)
        steps = changed["jobs"][R4_VERIFICATION_JOB]["steps"]
        steps[-2], steps[-1] = steps[-1], steps[-2]
        with self.assertRaisesRegex(AssertionError, "original R4 artifact name or upload order"):
            assert_artifact_upload_policy("ci.yml", changed)

        changed = copy.deepcopy(baseline)
        original_upload = changed["jobs"][R4_VERIFICATION_JOB]["steps"][-2]
        original_upload["with"]["path"] += (
            "\n" + R4_PROOF_DELIVERY_PATHS[0]
        )
        with self.assertRaisesRegex(AssertionError, "original R4 artifact name"):
            assert_artifact_upload_policy("ci.yml", changed)

        changed = copy.deepcopy(baseline)
        changed["jobs"][R4_VERIFICATION_JOB]["steps"].append(
            copy.deepcopy(changed["jobs"][R4_VERIFICATION_JOB]["steps"][-1])
        )
        with self.assertRaisesRegex(AssertionError, "only the two exact optional R4"):
            assert_artifact_upload_policy("ci.yml", changed)

        changed = copy.deepcopy(baseline)
        proof_upload = changed["jobs"][R4_VERIFICATION_JOB]["steps"][-1]
        changed["jobs"]["policy"]["steps"].append(proof_upload)
        with self.assertRaisesRegex(AssertionError, "only the two exact optional R4"):
            assert_artifact_upload_policy("ci.yml", changed)

        changed = copy.deepcopy(baseline)
        moved_proof = changed["jobs"][R4_VERIFICATION_JOB]["steps"].pop()
        changed["jobs"]["policy"]["steps"].append(moved_proof)
        with self.assertRaisesRegex(AssertionError, "artifact upload moved outside"):
            assert_artifact_upload_policy("ci.yml", changed)

    def test_r4_proof_source_inventory_includes_declared_inputs_and_static_includes(self) -> None:
        script = (ROOT / "scripts/ci/build-r4-verification.sh").read_text(encoding="utf-8")
        marker = "# R4_CONNECTION_PROOF_SOURCE_INVENTORY_BEGIN\n"
        start = script.index("<<'PYTHON'\n", script.index(marker)) + len("<<'PYTHON'\n")
        end = script.index("\nPYTHON\nchmod 600 \"$proof_source_inventory_script\"", start)
        helper_source = script[start:end] + "\n"

        with tempfile.TemporaryDirectory(prefix="r4-proof-inventory-") as temporary:
            temp_root = Path(temporary)
            helper = temp_root / "proof-source-inventory.py"
            helper.write_text(helper_source, encoding="utf-8")

            def fixture_repo(name: str) -> Path:
                repo = temp_root / name
                repo.mkdir()
                files = {
                    "Cargo.toml": "[workspace]\n",
                    "Cargo.lock": "version = 4\n",
                    "rust-toolchain.toml": "[toolchain]\nchannel = \"1.97.1\"\n",
                    "README.md": "not a declared compile input\n",
                    "crates/api-server/Cargo.toml": "[package]\nname = \"fixture\"\n",
                    "crates/api-server/examples/verify.rs": (
                        'const BYTES: &[u8] = include_bytes!("fixtures/proof.bin");\n'
                        'const TEXT: &str = include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/fixtures/root.txt"));\n'
                    ),
                    "crates/api-server/examples/fixtures/proof.bin": b"fixture bytes",
                    "crates/api-server/fixtures/root.txt": "fixture text\n",
                    "migrations/0001_fixture.sql": "SELECT 1;\n",
                }
                for relative, content in files.items():
                    path = repo / relative
                    path.parent.mkdir(parents=True, exist_ok=True)
                    if isinstance(content, bytes):
                        path.write_bytes(content)
                    else:
                        path.write_text(content, encoding="utf-8")
                subprocess.run(["git", "init", "--quiet", str(repo)], check=True, capture_output=True)
                subprocess.run(["git", "-C", str(repo), "add", "--all"], check=True, capture_output=True)
                return repo

            repo = fixture_repo("valid")
            output = temp_root / "valid-inventory.txt"
            result = subprocess.run(
                [sys.executable, str(helper), str(repo), str(output)],
                capture_output=True, text=True, timeout=5, check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            paths = output.read_text(encoding="utf-8").splitlines()
            self.assertEqual(paths, sorted(paths))
            self.assertEqual(
                set(paths),
                {
                    "Cargo.toml", "Cargo.lock", "rust-toolchain.toml",
                    "crates/api-server/Cargo.toml",
                    "crates/api-server/examples/verify.rs",
                    "crates/api-server/examples/fixtures/proof.bin",
                    "crates/api-server/fixtures/root.txt",
                    "migrations/0001_fixture.sql",
                },
            )
            self.assertNotIn("README.md", paths)
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)

            symlink_repo = fixture_repo("symlink")
            linked = symlink_repo / "crates/api-server/src/linked.rs"
            linked.parent.mkdir(parents=True, exist_ok=True)
            linked.symlink_to("../examples/verify.rs")
            subprocess.run(["git", "-C", str(symlink_repo), "add", "--all"], check=True, capture_output=True)
            symlink_output = temp_root / "symlink-inventory.txt"
            rejected_link = subprocess.run(
                [sys.executable, str(helper), str(symlink_repo), str(symlink_output)],
                capture_output=True, text=True, timeout=5, check=False,
            )
            self.assertNotEqual(rejected_link.returncode, 0)
            self.assertFalse(symlink_output.exists())

            newline_repo = fixture_repo("newline")
            newline_source = newline_repo / "bad\nsource.rs"
            newline_source.write_text("fn main() {}\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(newline_repo), "add", "--all"], check=True, capture_output=True)
            newline_output = temp_root / "newline-inventory.txt"
            rejected_newline = subprocess.run(
                [sys.executable, str(helper), str(newline_repo), str(newline_output)],
                capture_output=True, text=True, timeout=5, check=False,
            )
            self.assertNotEqual(rejected_newline.returncode, 0)
            self.assertFalse(newline_output.exists())

    def test_r4_proof_source_hashes_reject_unsafe_paths_and_symlinks(self) -> None:
        script = (ROOT / "scripts/ci/build-r4-verification.sh").read_text(encoding="utf-8")
        marker = "# R4_CONNECTION_PROOF_SOURCE_HASH_BEGIN\n"
        start = script.index("<<'PYTHON'\n", script.index(marker)) + len("<<'PYTHON'\n")
        end = script.index("\nPYTHON\n# R4_CONNECTION_PROOF_SOURCE_HASH_END", start)
        helper_source = script[start:end] + "\n"
        with tempfile.TemporaryDirectory(prefix="r4-proof-hashes-") as temporary:
            temp_root = Path(temporary)
            helper = temp_root / "proof-source-hashes.py"
            helper.write_text(helper_source, encoding="utf-8")
            source_root = temp_root / "source"
            source_root.mkdir()
            source = source_root / "Cargo.toml"
            source.write_text("[workspace]\n", encoding="utf-8")
            inventory = temp_root / "paths.txt"
            output = temp_root / "hashes.tsv"

            def invoke() -> subprocess.CompletedProcess:
                return subprocess.run(
                    [sys.executable, str(helper), str(inventory), str(output), str(source_root)],
                    capture_output=True, text=True, timeout=5, check=False,
                )

            inventory.write_text("Cargo.toml\n", encoding="utf-8")
            result = invoke()
            self.assertEqual(result.returncode, 0, result.stderr)
            expected_digest = hashlib.sha256(source.read_bytes()).hexdigest()
            self.assertEqual(output.read_text(), f"Cargo.toml\t{expected_digest}\n")
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)

            output.unlink()
            inventory.write_text("../Cargo.toml\n", encoding="utf-8")
            self.assertNotEqual(invoke().returncode, 0)
            self.assertFalse(output.exists())

            inventory.write_text("Cargo.toml\nCargo.toml\n", encoding="utf-8")
            self.assertNotEqual(invoke().returncode, 0)
            self.assertFalse(output.exists())

            link = source_root / "linked.rs"
            link.symlink_to(source)
            inventory.write_text("linked.rs\n", encoding="utf-8")
            self.assertNotEqual(invoke().returncode, 0)
            self.assertFalse(output.exists())

    def test_r4_proof_receipt_binds_identity_binary_and_stable_source_map(self) -> None:
        script = (ROOT / "scripts/ci/build-r4-verification.sh").read_text(encoding="utf-8")
        marker = "# R4_CONNECTION_PROOF_RECEIPT_BEGIN\n"
        start = script.index("<<'PYTHON'\n", script.index(marker)) + len("<<'PYTHON'\n")
        end = script.index("\nPYTHON\n# R4_CONNECTION_PROOF_RECEIPT_END", start)
        helper_source = script[start:end] + "\n"
        expected_fields = {
            "schema", "git_commit", "toolchain", "target", "profile",
            "workflow_run_id", "workflow_run_attempt", "binary_sha256", "source_hashes",
        }

        with tempfile.TemporaryDirectory(prefix="r4-proof-receipt-") as temporary:
            temp_root = Path(temporary)
            helper = temp_root / "proof-receipt.py"
            helper.write_text(helper_source, encoding="utf-8")

            def fixture(name: str, mutation: str | None = None):
                base = temp_root / name
                build_root = base / "build"
                proof_dir = build_root / "proof-delivery"
                delivery_dir = build_root / "delivery"
                source_root = base / "source"
                proof_dir.mkdir(mode=0o700, parents=True)
                proof_dir.chmod(0o700)
                delivery_dir.mkdir()
                source_root.mkdir()
                source_file = source_root / "Cargo.toml"
                source_file.write_text("[workspace]\n", encoding="utf-8")
                source_digest = hashlib.sha256(source_file.read_bytes()).hexdigest()
                paths = "Cargo.toml\n" if mutation != "unsafe-path" else "../Cargo.toml\n"
                for path_name in (
                    "proof-source-paths.txt", "proof-source-paths-before.txt",
                    "proof-source-paths-after.txt", "proof-source-paths-after-host.txt",
                ):
                    path = build_root / path_name
                    path.write_text(paths, encoding="utf-8")
                    path.chmod(0o600)
                hash_path = "Cargo.toml" if mutation != "unsafe-path" else "../Cargo.toml"
                hash_text = f"{hash_path}\t{source_digest}\n"
                for path_name in ("proof-source-hashes-before.tsv", "proof-source-hashes-after.tsv"):
                    path = build_root / path_name
                    path.write_text(hash_text, encoding="utf-8")
                    path.chmod(0o600)

                proof_binary = proof_dir / "verify_approved_simulation_connection"
                proof_bytes = b"\x7fELFproof-fixture"
                proof_binary.write_bytes(proof_bytes)
                proof_binary.chmod(0o755)
                runner_binary = delivery_dir / "owner-beta-simulation-runner"
                runner_bytes = b"\x7fELFrunner-fixture"
                runner_binary.write_bytes(runner_bytes)
                runner_binary.chmod(0o755)
                commit = "a" * 40
                run_id = "12345"
                attempt = "2"
                toolchain = "rustc-1.97.1-8bab26f4f"
                metadata_run = "12346" if mutation == "wrong-identity" else run_id
                metadata_digest = "0" * 64 if mutation == "wrong-proof-hash" else hashlib.sha256(proof_bytes).hexdigest()
                metadata = {
                    "git_commit": commit, "toolchain": toolchain,
                    "target": "x86_64-unknown-linux-musl", "profile": "release",
                    "workflow_run_id": metadata_run, "workflow_run_attempt": attempt,
                    "binary_sha256": metadata_digest, "binary_size_bytes": str(len(proof_bytes)),
                }
                metadata_path = build_root / "proof-build-metadata.txt"
                metadata_path.write_text("".join(f"{key}={value}\n" for key,value in metadata.items()), encoding="ascii")
                metadata_path.chmod(0o600)
                runner_receipt = {
                    "schema": "owner-beta-simulation-build-v1", "git_commit": commit,
                    "toolchain": toolchain, "target": "x86_64-unknown-linux-musl",
                    "profile": "release", "workflow_run_id": run_id,
                    "workflow_run_attempt": attempt,
                    "binary_sha256": hashlib.sha256(runner_bytes).hexdigest(),
                    "source_hashes": {"Cargo.toml": source_digest},
                }
                if mutation == "wrong-runner-binding":
                    runner_receipt["workflow_run_attempt"] = "3"
                runner_path = delivery_dir / "simulation-runner-provenance.json"
                runner_text = json.dumps(runner_receipt, sort_keys=True, separators=(",", ":"))
                if mutation == "duplicate-runner-key":
                    runner_text = runner_text.replace('"schema":', '"schema":"duplicate","schema":', 1)
                runner_path.write_text(runner_text + "\n", encoding="utf-8")
                runner_path.chmod(0o600)
                if mutation == "receipt-exists":
                    (proof_dir / "connection-proof-provenance.json").write_text("{}\n")
                    (proof_dir / "connection-proof-provenance.json").chmod(0o600)
                return build_root, proof_dir, runner_path, source_root, commit, run_id, attempt

            valid_args = fixture("valid")
            command = [sys.executable, str(helper), *(str(x) for x in valid_args[:4]), *valid_args[4:]]
            accepted = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            receipt_path = valid_args[1] / "connection-proof-provenance.json"
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            self.assertEqual(set(receipt), expected_fields)
            self.assertEqual(receipt["schema"], "owner-beta-simulation-connection-proof-build-v1")
            self.assertEqual(list(receipt["source_hashes"]), ["Cargo.toml"])
            self.assertEqual(receipt_path.stat().st_mode & 0o777, 0o600)

            for case in (
                "wrong-identity", "wrong-proof-hash", "wrong-runner-binding",
                "duplicate-runner-key", "unsafe-path", "receipt-exists",
            ):
                with self.subTest(case=case):
                    values = fixture(case, case)
                    args = [sys.executable, str(helper), *(str(x) for x in values[:4]), *values[4:]]
                    rejected = subprocess.run(args, capture_output=True, text=True, timeout=5, check=False)
                    self.assertNotEqual(rejected.returncode, 0)
                    if case != "receipt-exists":
                        self.assertFalse((values[1] / "connection-proof-provenance.json").exists())

    def test_r4_artifact_exception_rejects_scope_expansion(self) -> None:
        _, baseline = load_workflow("ci.yml")
        changed = copy.deepcopy(baseline)
        changed["jobs"]["policy"]["steps"].append(
            {"uses": R4_UPLOAD_ACTION, "with": {"path": "**/*"}}
        )
        with self.assertRaisesRegex(AssertionError, "only the two exact optional R4"):
            assert_artifact_upload_policy("ci.yml", changed)

        changed = copy.deepcopy(baseline)
        changed_upload = changed["jobs"][R4_VERIFICATION_JOB]["steps"][-2]
        changed_upload["with"]["path"] = "${{ runner.temp }}/r4-verification-build/**"
        with self.assertRaisesRegex(AssertionError, "original R4 artifact name"):
            assert_artifact_upload_policy("ci.yml", changed)

        changed = copy.deepcopy(baseline)
        changed["jobs"][R4_VERIFICATION_JOB]["steps"][-2].pop("if")
        with self.assertRaisesRegex(AssertionError, "original artifact upload must be success-only"):
            assert_artifact_upload_policy("ci.yml", changed)

        changed = copy.deepcopy(baseline)
        changed["jobs"][R4_VERIFICATION_JOB]["if"] = "${{ always() }}"
        with self.assertRaisesRegex(AssertionError, "trigger broadened"):
            assert_r4_verification_job(changed)

        changed = copy.deepcopy(baseline)
        changed["on"]["workflow_dispatch"]["inputs"]["r4_verification_build"][
            "default"
        ] = "true"
        with self.assertRaisesRegex(AssertionError, "default false"):
            assert_r4_verification_job(changed)

        _, smoke = load_workflow("research-smoke.yml")
        changed_smoke = copy.deepcopy(smoke)
        changed_smoke["jobs"][next(iter(changed_smoke["jobs"]))]["steps"].append(
            {"uses": R4_UPLOAD_ACTION, "with": {"path": "output"}}
        )
        with self.assertRaisesRegex(AssertionError, "not approved in this workflow"):
            assert_artifact_upload_policy("research-smoke.yml", changed_smoke)

    def test_paper_dev_artifact_allowlist_rejects_scope_and_condition_mutations(self) -> None:
        _, baseline = load_workflow("ci.yml")
        assert_artifact_upload_policy("ci.yml", baseline)
        name = "Upload development Paper image build evidence"
        for key, value in (
            ("path", "${{ runner.temp }}/**"),
            ("path", PAPER_BUILD_EVIDENCE_PATH + "\nprovider-data.json"),
            ("name", "unbound"), ("retention-days", "30"),
        ):
            changed = copy.deepcopy(baseline)
            upload = next(row for row in changed["jobs"]["paper-image-integration"]["steps"]
                          if row.get("name") == name)
            upload["with"][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(AssertionError):
                assert_artifact_upload_policy("ci.yml", changed)
        changed = copy.deepcopy(baseline)
        upload = next(row for row in changed["jobs"]["paper-image-integration"]["steps"]
                      if row.get("name") == name)
        upload["uses"] = "actions/upload-artifact@v4"
        with self.assertRaises(AssertionError):
            assert_artifact_upload_policy("ci.yml", changed)
        for step_id, step_name in (
            ("paper-build-evidence", None),
            (None, "Summarize development Paper image build evidence"),
        ):
            changed = copy.deepcopy(baseline)
            target = next(row for row in changed["jobs"]["paper-image-integration"]["steps"]
                          if (step_id is None or row.get("id") == step_id)
                          and (step_name is None or row.get("name") == step_name))
            target["if"] = "success()"
            with self.subTest(step=step_id or step_name), self.assertRaises(AssertionError):
                assert_artifact_upload_policy("ci.yml", changed)
        changed = copy.deepcopy(baseline)
        paper_steps = changed["jobs"]["paper-image-integration"]["steps"]
        upload = next(row for row in paper_steps if row.get("name") == name)
        changed["jobs"]["policy"]["steps"].append(paper_steps.pop(paper_steps.index(upload)))
        with self.assertRaises(AssertionError):
            assert_artifact_upload_policy("ci.yml", changed)

    def test_cache_policy_rejects_path_expansion_gate_skips_and_untrusted_saves(self) -> None:
        _, baseline = load_workflow("ci.yml")
        for bad_path in ("~/.cargo", "~/.cargo/credentials.toml", "target/", "node_modules", "data/phase0", "${{ runner.temp }}/receipts"):
            changed = copy.deepcopy(baseline)
            step = next(step for step in changed["jobs"]["clippy"]["steps"] if step.get("id") == "cargo-download-restore")
            step["with"]["path"] = bad_path
            with self.subTest(path=bad_path), self.assertRaisesRegex(AssertionError, "not allowlisted"):
                assert_cache_policy(changed)
        changed = copy.deepcopy(baseline)
        step = next(step for step in changed["jobs"]["web"]["steps"] if step.get("id") == "npm-install")
        step["if"] = "steps.npm-restore.outputs.cache-hit != 'true'"
        with self.assertRaisesRegex(AssertionError, "must not skip"):
            assert_cache_policy(changed)
        for clause in ("github.repository == 'sihioov/Lagrange'", "steps.npm-restore.outputs.cache-hit != 'true'"):
            changed = copy.deepcopy(baseline)
            step = next(step for step in changed["jobs"]["web"]["steps"] if step.get("id") == "npm-save")
            step["if"] = step["if"].replace(clause, "true")
            with self.subTest(clause=clause), self.assertRaisesRegex(AssertionError, "trust/miss"):
                assert_cache_policy(changed)
        mutations = (
            (
                CACHE_SAVE_WORKFLOW_PREFIX + " && ",
                "",
                "cache saves must come only from the original CI workflow's main pushes",
            ),
            (
                "github.ref == 'refs/heads/main'",
                "true",
                "cache saves must come only from the original CI workflow's main pushes",
            ),
            (
                " || github.event_name == 'workflow_dispatch'",
                "",
                "save condition expands event/trust boundary",
            ),
        )
        for clause, replacement, message in mutations:
            changed = copy.deepcopy(baseline)
            step = next(step for step in changed["jobs"]["web"]["steps"] if step.get("id") == "npm-save")
            step["if"] = step["if"].replace(clause, replacement)
            with self.subTest(clause=clause), self.assertRaisesRegex(AssertionError, message):
                assert_cache_policy(changed)

    def test_cache_save_guards_cover_every_ci_writer_and_develop_fallback(self) -> None:
        _, ci = load_workflow("ci.yml")
        assert_cache_policy(ci, "ci.yml")
        save_steps = [
            step
            for job in ci["jobs"].values()
            for step in job.get("steps", [])
            if step.get("uses", "").startswith("actions/cache/save@")
            and step.get("id") != "paper-d1-cache-save"
        ]
        self.assertEqual(len(save_steps), 9)
        for step in save_steps:
            self.assertTrue(step["if"].endswith(f"&& {CACHE_SAVE_EVENT_GUARD}"), step["id"])
        _, develop = load_workflow("develop-ci.yml")
        self.assertEqual(develop["jobs"]["full-ci"]["uses"], "./.github/workflows/ci.yml")

    def test_workflow_and_job_env_reject_runner_context(self) -> None:
        for name in ("ci.yml", "research-smoke.yml", DEV_WORKFLOW, "develop-ci.yml"):
            _, baseline = load_workflow(name)
            assert_cache_policy(baseline, name)  # Step-level runner paths remain valid.
            for job_id in (None, *baseline["jobs"]):
                for value in ("${{ runner.temp }}", "${{ runner['temp'] }}", "${{ format('{0}', runner.temp) }}"):
                    changed = copy.deepcopy(baseline)
                    location = changed if job_id is None else changed["jobs"][job_id]
                    location.setdefault("env", {})["BAD_CACHE_PATH"] = value
                    with self.subTest(workflow=name, job=job_id, value=value), self.assertRaisesRegex(AssertionError, "runner context unavailable"):
                        assert_cache_policy(changed, name)
            literal = copy.deepcopy(baseline)
            literal["env"] = {"LITERAL": "runner.temp", "EXPRESSION_LITERAL": "${{ 'runner.temp' }}"}
            assert_cache_policy(literal, name)

    def test_cache_runtime_initialization_precedes_consumers(self) -> None:
        for name in ("ci.yml", "research-smoke.yml", DEV_WORKFLOW):
            _, workflow = load_workflow(name)
            for job_id, job in workflow["jobs"].items():
                if job_id not in CACHE_RUNTIME_ENVS:
                    continue
                assert_cache_runtime_env(job_id, job)
                changed = copy.deepcopy(job)
                initializer = next(step for step in changed["steps"] if step.get("id") == "cache-epoch")
                initializer["run"] = initializer["run"].replace('>>"$GITHUB_ENV"', '>>"$GITHUB_OUTPUT"')
                with self.subTest(job=job_id, mutation="wrong destination"), self.assertRaisesRegex(AssertionError, "initializer missing or mismatched"):
                    assert_cache_runtime_env(job_id, changed)
                changed = copy.deepcopy(job)
                steps = changed["steps"]
                initializer = next(step for step in steps if step.get("id") == "cache-epoch")
                steps.remove(initializer)
                consumer = next(step for step in steps if step.get("id") == CACHE_FIRST_CONSUMERS[job_id])
                steps.insert(steps.index(consumer) + 1, initializer)
                with self.subTest(job=job_id, mutation="late initializer"), self.assertRaisesRegex(AssertionError, "before consumer"):
                    assert_cache_runtime_env(job_id, changed)
                changed = copy.deepcopy(job)
                initializer = next(step for step in changed["steps"] if step.get("id") == "cache-epoch")
                variable = next(iter(CACHE_RUNTIME_ENVS[job_id]))
                initializer["run"] += f'printf "%s" "${variable}"\n'
                with self.subTest(job=job_id, mutation="same step consumer"), self.assertRaisesRegex(AssertionError, "must not be consumed"):
                    assert_cache_runtime_env(job_id, changed)

    def test_cache_epoch_is_ascii_validated_through_environment(self) -> None:
        for name in ("ci.yml", "research-smoke.yml"):
            _, workflow = load_workflow(name)
            self.assertEqual(workflow["on"]["workflow_dispatch"]["inputs"]["cache_epoch"]["type"], "string")
            for job_id, job in workflow["jobs"].items():
                steps = job["steps"]
                if not any("actions/cache/restore@" in step.get("uses", "")
                           and step.get("id") != "paper-d1-cache-restore" for step in steps):
                    continue
                validator = next(step for step in steps if step.get("id") == "cache-epoch")
                self.assertIn("github.event.inputs.cache_epoch", validator["env"]["CACHE_EPOCH_INPUT"])
                self.assertIn("export LC_ALL=C", validator["run"])
                self.assertNotIn("${{", validator["run"])
                with tempfile.TemporaryDirectory(prefix="cache-epoch-") as temp:
                    sentinel = Path(temp) / "must-not-run"
                    output = Path(temp) / "output"
                    github_env = Path(temp) / "env"
                    runner_temp = Path(temp) / "runner temp"
                    for value in ("epoch_1.2-good", "", f"$(touch {sentinel})", "époch", "a\nvalue", "a" * 65):
                        output.write_text("")
                        github_env.write_text("")
                        env = {"PATH": os.defpath, "CACHE_EPOCH_INPUT": value, "GITHUB_OUTPUT": str(output), "GITHUB_ENV": str(github_env), "RUNNER_TEMP": str(runner_temp)}
                        result = subprocess.run(["bash", "-eu", "-c", validator["run"]], env=env, capture_output=True, text=True, timeout=5)
                        self.assertEqual(result.returncode, 0 if value == "epoch_1.2-good" else 2)
                        self.assertFalse(sentinel.exists())
                        if result.returncode:
                            self.assertEqual(github_env.read_text(), "", "invalid namespace wrote runtime cache env")
                            self.assertEqual(output.read_text(), "")
                            continue
                        expected = {variable: str(runner_temp / suffix) for variable, suffix in CACHE_RUNTIME_ENVS[job_id].items()}
                        self.assertEqual(github_env.read_text().splitlines(), [f"{variable}={path}" for variable, path in expected.items()])
                        self.assertEqual(output.read_text(), f"value={value}\n")
                        for variable, path in expected.items():
                            kind = {"CARGO_TARGET_DIR": "cargo-target", "NPM_CONFIG_CACHE": "npm", "UV_CACHE_DIR": "uv"}[variable]
                            restore = next(step for step in steps if step.get("id") == f"{kind}-restore")
                            cache_path = restore["with"]["path"].replace("${{ runner.temp }}", str(runner_temp))
                            self.assertEqual(cache_path, path + ("/_cacache" if variable == "NPM_CONFIG_CACHE" else ""))

    def test_preflight_lifecycle_and_hosted_powershell_parse(self) -> None:
        _, workflow = load_workflow("ci.yml")
        jobs = workflow["jobs"]
        for job_id in ("format", "clippy", "workspace-tests", "postgres-integration-validation"):
            commands = command_lines(jobs[job_id])
            install = "rustup toolchain install 1.97.1 --profile minimal --component rustfmt --component clippy"
            first_preflight = next(line for line in commands if "dev-check.py preflight" in line)
            self.assertLess(commands.index(install), commands.index(first_preflight), job_id)
        commands = command_lines(jobs["workspace-tests"])
        preflight = "python3 scripts/qa/dev-check.py preflight --profile rust --stage integration --environment ci"
        self.assertLess(commands.index("uv sync --project nt --locked"), commands.index(preflight))
        self.assertLess(commands.index("python scripts/ci/prepare_phase0.py --root data/phase0"), commands.index(preflight))
        self.assertLess(commands.index(preflight), commands.index("docker compose -f deploy/qa/qa-db.compose.yml up -d --wait"))
        policy_commands = "\n".join(command_lines(jobs["policy"]))
        self.assertIn("python -m unittest scripts.ci.test_ci_contract scripts.ci.test_cache_evidence scripts.ci.test_ubuntu_apt_mirrors scripts.ci.test_build_version scripts.ci.test_pr_route -v", policy_commands.splitlines())
        self.assertIn("python -m unittest scripts.ci.test_develop_ci -v", policy_commands.splitlines())
        self.assertIn("python -m unittest discover -s deploy/db/integration-validation -p 'test_r5_paper_sql.py' -v", policy_commands)
        self.assertIn("python -m unittest discover -s scripts/qa -p 'test_dev_check.py' -v", policy_commands)
        parser = next(step for step in jobs["policy"]["steps"] if step.get("shell") == "pwsh")
        self.assertIn("Language.Parser]::ParseFile", parser["run"])
        self.assertNotIn("&", parser["run"])
        self.assertNotIn("verify-all.ps1", "\n".join(step.get("run", "") for step in jobs["policy"]["steps"] if step is not parser))

    def test_smoke_build_cache_keeps_private_builder_and_cold_probes(self) -> None:
        _, workflow = load_workflow("research-smoke.yml")
        text = (WORKFLOWS / "research-smoke.yml").read_text()
        self.assertIn("docker buildx create --driver docker-container --name", text)
        self.assertNotRegex(text, r"\s--use(?:\s|$)")
        self.assertNotIn("buildx prune", text)
        self.assertNotIn("system prune", text)
        for step in workflow["jobs"]["research-smoke"]["steps"]:
            if step.get("id") in {"docker-worker-save", "docker-candidate-save"}:
                self.assertIn("cache_promoted == 'true'", step["if"])
        script = (ROOT / "scripts/qa/research-worker-smoke.sh").read_text()
        self.assertIn('build_options=(--builder "$buildx_builder")', script)
        self.assertIn('if [ "${GITHUB_ACTIONS:-}" = true ]; then', script)
        self.assertIn("mode=max,ignore-error=true", script)
        self.assertIn("dkr build --no-cache", script)
        probe = script.split("raw_init_ownership_probe() (", 1)[1].split("raw_init_ownership_probe\n", 1)[0]
        self.assertEqual(len(re.findall(r"^  dkr volume create ", probe, re.MULTILINE)), 6)

    def test_smoke_builder_identity_accepts_buildx_labels_and_rejects_unknown_versions(self) -> None:
        _, workflow = load_workflow("research-smoke.yml")
        step = next(step for step in workflow["jobs"]["research-smoke"]["steps"] if step.get("id") == "buildx")
        fake_docker = '''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["FAKE_DOCKER_LOG"], "a", encoding="utf-8") as log:
    log.write(json.dumps(args) + "\\n")
if args == ["buildx", "create", "--driver", "docker-container", "--name", "fixture-builder"]:
    print("fixture-builder")
elif args == ["buildx", "inspect", "fixture-builder", "--bootstrap"]:
    print(os.environ["FAKE_INSPECTION"])
elif args == ["version", "--format", "{{.Server.Version}}"]:
    print("28.5.1")
elif args == ["compose", "version", "--short"]:
    print("2.39.0")
elif args == ["buildx", "version"]:
    print("github.com/docker/buildx v0.36.1 fixture")
else:
    raise SystemExit("unexpected fake Docker invocation")
'''
        cases = {
            "legacy": ("BuildKit:       v0.33.1\n", True),
            "current": ("BuildKit version:  v0.33.1\n", True),
            "prerelease": ("  BuildKit version: v0.33.1-rc1\n", True),
            "missing": ("Status: running\n", False),
            "empty": ("BuildKit version: \n", False),
            "malformed": ("BuildKit version: unknown\n", False),
            "lookalike": ("OtherBuildKit version: v0.33.1\n", False),
            "ambiguous": ("BuildKit: v0.33.1\nBuildKit version: v0.34.0\n", False),
        }
        identities = {}
        with tempfile.TemporaryDirectory(prefix="builder-identity-") as temp:
            root = Path(temp)
            docker = root / "docker"
            docker.write_text(fake_docker)
            docker.chmod(0o700)
            for name, (inspection, expected_success) in cases.items():
                with self.subTest(case=name):
                    output, calls = root / "output", root / "calls"
                    output.write_text("")
                    calls.write_text("")
                    env = {
                        "PATH": str(root) + os.pathsep + os.defpath,
                        "RESEARCH_SMOKE_BUILDER": "fixture-builder",
                        "GITHUB_OUTPUT": str(output),
                        "FAKE_DOCKER_LOG": str(calls),
                        "FAKE_INSPECTION": "Name: fixture-builder\nDriver: docker-container\nNodes:\n" + inspection,
                        "ImageOS": "ubuntu24",
                        "ImageVersion": "fixture",
                    }
                    result = subprocess.run(["bash", "-eu", "-c", step["run"]], env=env, capture_output=True, text=True, timeout=5)
                    self.assertEqual(result.returncode, 0 if expected_success else 1, result.stderr)
                    invocations = [json.loads(line) for line in calls.read_text().splitlines()]
                    self.assertEqual(invocations[:2], [
                        ["buildx", "create", "--driver", "docker-container", "--name", "fixture-builder"],
                        ["buildx", "inspect", "fixture-builder", "--bootstrap"],
                    ])
                    if expected_success:
                        values = dict(line.split("=", 1) for line in output.read_text().splitlines())
                        self.assertEqual(values["builder"], "fixture-builder")
                        self.assertRegex(values["identity"], r"^[0-9a-f]{64}$")
                        self.assertEqual(len(invocations), 5)
                        identities[name] = values["identity"]
                    else:
                        self.assertEqual(output.read_text(), "")
                        self.assertEqual(len(invocations), 2)
                        self.assertIn("exactly one BuildKit version", result.stderr)
        self.assertEqual(identities["legacy"], identities["current"])
        self.assertNotEqual(identities["current"], identities["prerelease"])

    def test_smoke_cache_ignores_missing_export_and_promotes_only_valid_layout(self) -> None:
        source = (ROOT / "scripts/qa/research-worker-smoke.sh").read_text()
        functions = source.split("configure_service_build_cache() {", 1)[1].split('context_audit_tag="', 1)[0]
        functions = "configure_service_build_cache() {" + functions
        with tempfile.TemporaryDirectory(prefix="smoke-cache-functions-") as temp:
            root = Path(temp)
            imported = root / "import/research-worker"
            exported = root / "new/research-worker"
            imported.mkdir(parents=True)
            exported.mkdir(parents=True)
            override = root / "override.json"
            preamble = (
                "set -euo pipefail\nhosted_build_cache=1\nresearch_worker_cache_promoted=false\nresearch_worker_cache_bytes=unavailable\n"
                f"import_root={shlex.quote(str(root / 'import'))}\nnew_root={shlex.quote(str(root / 'new'))}\ncompose_override={shlex.quote(str(override))}\n"
            )
            def execute(body):
                return subprocess.run(["bash", "-c", preamble + functions + body], capture_output=True, text=True, timeout=5, check=True)
            result = execute("configure_service_build_cache research-worker\npromote_service_build_cache research-worker\nprintf '%s' \"$research_worker_cache_promoted\"\n")
            self.assertEqual(result.stdout, "false")
            self.assertNotIn("cache_from", json.loads(override.read_text())["services"]["research-worker"]["build"])
            old_index = '{"manifests":[{"digest":"sha256:old"}]}\n'
            imported.joinpath("index.json").write_text(old_index)
            imported.joinpath("blobs/sha256").mkdir(parents=True)
            imported.joinpath("blobs/sha256/old").write_text("old")
            execute("configure_service_build_cache research-worker\n")
            build = json.loads(override.read_text())["services"]["research-worker"]["build"]
            self.assertEqual(build["cache_from"], [f"type=local,src={imported}"])
            self.assertEqual(imported.joinpath("index.json").read_text(), old_index)
            new_index = '{"manifests":[{"digest":"sha256:new"}]}\n'
            exported.joinpath("index.json").write_text(new_index)
            exported.joinpath("blobs/sha256").mkdir(parents=True)
            exported.joinpath("blobs/sha256/new").write_text("new")
            result = execute("promote_service_build_cache research-worker\nprintf '%s' \"$research_worker_cache_promoted\"\n")
            self.assertEqual(result.stdout, "true")
            self.assertFalse(imported.joinpath("blobs/sha256/old").exists())
            self.assertTrue(imported.joinpath("blobs/sha256/new").exists())
            self.assertEqual(imported.joinpath("index.json").read_text(), new_index)
            self.assertFalse(exported.exists())

    def _run_smoke_bake_helper(self, case="valid", service="research-worker", warm=False, sequence=False):
        source = (ROOT / "scripts/qa/research-worker-smoke.sh").read_text()
        functions = "configure_service_build_cache() {" + source.split("configure_service_build_cache() {", 1)[1].split('context_audit_tag="', 1)[0]
        fake = '''import json, os, pathlib, sys
kind, *args = sys.argv[1:]
entry = {"kind": kind, "argv": args}
if kind == "dkr":
    entry["printed"] = json.loads(pathlib.Path(args[args.index("--file") + 1]).read_text())
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(json.dumps(entry) + "\\n")
case = os.environ["FAKE_CASE"]
if kind == "dkr":
    raise SystemExit(42 if case == "bake-failure" else 0)
if "--print" not in args:
    raise SystemExit(0)
if case == "print-failure":
    raise SystemExit(41)
if case == "malformed":
    print("{")
    raise SystemExit(0)
service = args[-1]
override_path = pathlib.Path(os.environ["FAKE_OVERRIDE"])
override = json.loads(override_path.read_text())
build = override["services"][service]["build"]
target = {"context": "/fixture/context", "dockerfile": "/fixture/context/Dockerfile", "tags": ["fixture/" + service + ":local"], "args": {"LAGRANGE_CODE_COMMIT": "0" * 40}, "labels": {"fixture": "preserved"}, "cache-to": build["cache_to"], "output": ["type=docker"]}
if "cache_from" in build:
    target["cache-from"] = build["cache_from"]
value = {"group": {"default": {"targets": [service]}}, "target": {service: target}}
if case in ("auxiliary", "compose-2.38"):
    value["target"].update({"db-migrate": {"context": "/unused"}, "db-role-bootstrap": {"context": "/unused"}})
if case == "compose-2.38": target["output"] = ["type=docker,load=true,push=false"]
if case == "auxiliary-group":
    value["target"]["db-migrate"] = dict(target)
    value["group"]["default"]["targets"].append("db-migrate")
if case == "other-rust": value["target"]["candidate-runner" if service == "research-worker" else "research-worker"] = dict(target)
if case == "inherits": target["inherits"] = ["db-migrate"]
if case == "target-stage": target["target"] = "target:db-migrate"
if case == "bad-target": value["target"][service] = []
if case == "bad-root": value = None
if case == "duplicate":
    print('{"group":{},"group":{},"target":{}}')
    raise SystemExit(0)
if case == "extra-target": value["target"]["other"] = dict(target)
if case == "extra-group": value["group"]["default"]["targets"].append("other")
if case == "dependency": target["contexts"] = {"other": "target:other"}
if case == "target-context": target["context"] = "target:other"
if case == "bad-export": target["cache-to"] = ["type=local,dest=/unapproved,mode=max,ignore-error=true"]
if case in ("bad-import", "unexpected-import"): target["cache-from"] = ["type=local,src=/unapproved"]
if case == "push": target["output"] = ["type=image,push=true"]
if case == "docker-push": target["output"] = ["type=docker,load=true,push=true"]
if case == "docker-dest": target["output"] = ["type=docker,load=true,push=false,dest=/unapproved"]
if case == "multiple-outputs": target["output"] = ["type=docker,load=true,push=false", "type=registry"]
if case == "file-output": target["output"] = ["type=local,dest=/unapproved"]
if case == "privilege": target["entitlements"] = ["security.insecure", "network.host"]
if case == "bad-args": target["args"] = False
if case == "bad-override":
    override["services"]["other"] = {}
    override_path.write_text(json.dumps(override))
if case == "objects":
    for key in ("cache-to", "cache-from"):
        if key in target: target[key] = [dict(item.split("=", 1) for item in value.split(",")) for value in target[key]]
    target["output"] = [{"type": "docker"}]
print(json.dumps(value))
'''
        with tempfile.TemporaryDirectory(prefix="smoke-bake-helper-") as temp:
            root = Path(temp)
            work = root / "work"
            work.mkdir(mode=0o700)
            imported, exported = root / "cache/import", root / "cache/new"
            if case == "wildcard":
                exported = root / "cache/new*"
            if warm:
                for name in ("research-worker", "candidate-runner"):
                    cache = imported / name
                    (cache / "blobs").mkdir(parents=True)
                    (cache / "index.json").write_text('{"manifests":[{}]}')
            fake_path, log, override = root / "fake.py", root / "calls.jsonl", work / "override.json"
            fake_path.write_text(fake)
            env = {"PATH": os.defpath, "FAKE_LOG": str(log), "FAKE_CASE": case, "FAKE_OVERRIDE": str(override)}
            local = case == "local"
            preamble = (
                "set -euo pipefail\n"
                f"temp_root={shlex.quote(str(work))}\ncompose_override={shlex.quote(str(override))}\n"
                f"import_root={shlex.quote(str(imported))}\nnew_root={shlex.quote(str(exported))}\n"
                f"hosted_build_cache={0 if local else 1}\nbuildx_builder=fixture-builder\n"
                + ("build_options=()\n" if local else "build_options=(--builder fixture-builder)\n")
                + "research_worker_cache_promoted=false\ncandidate_runner_cache_promoted=false\nbuild_seconds=0\n"
                + "retained_eod_publication_smoke=0\n"
                + f"rc() {{ python3 {shlex.quote(str(fake_path))} rc \"$@\"; }}\n"
                + f"dkr() {{ python3 {shlex.quote(str(fake_path))} dkr \"$@\"; }}\n"
                + "fail() { exit 1; }\n"
            )
            if sequence:
                body = "if ! configure_service_build_cache research-worker; then" + source.split("if ! configure_service_build_cache research-worker; then", 1)[1].split("command -v cargo", 1)[0]
            else:
                body = "" if case == "unavailable" else "configure_service_build_cache research-worker\n"
                if service == "candidate-runner":
                    body = "configure_service_build_cache candidate-runner\n"
                body += f"build_service_image {shlex.quote(service)}\n"
            result = subprocess.run(["bash", "-c", preamble + functions + body], env=env, capture_output=True, text=True, timeout=5)
            calls = [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []
            printed = {p.name: p.read_text() for p in work.glob("*.bake.json")}
            return result, calls, printed, str(work), str(imported), str(exported)

    def test_smoke_bake_build_grants_only_service_cache_paths(self) -> None:
        for service in ("research-worker", "candidate-runner"):
            for warm in (False, True):
                with self.subTest(service=service, warm=warm):
                    result, calls, printed, work, imported, exported = self._run_smoke_bake_helper(service=service, warm=warm)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(calls[0], {"kind": "rc", "argv": ["build", "--print", service]})
                    expected = ["buildx", "bake", "--builder", "fixture-builder", "--file", f"{work}/build-{service}.bake.json", "--load", "--allow", f"fs.write={exported}/{service}"]
                    if warm:
                        expected += ["--allow", f"fs.read={imported}/{service}"]
                    self.assertEqual(calls[1]["argv"], expected + [service])
                    self.assertEqual(len(calls), 2)
                    value = json.loads(printed[f"build-{service}.bake.json"])
                    self.assertEqual(value, calls[1]["printed"])
                    self.assertEqual(printed[f"build-{service}.bake.json"], json.dumps(value) + "\n")
                    self.assertEqual(value["target"][service]["context"], "/fixture/context")
                    self.assertEqual(value["target"][service]["dockerfile"], "/fixture/context/Dockerfile")
                    self.assertEqual(value["target"][service]["args"], {"LAGRANGE_CODE_COMMIT": "0" * 40})
                    self.assertEqual(value["target"][service]["labels"], {"fixture": "preserved"})
                    self.assertEqual(value["target"][service]["tags"], [f"fixture/{service}:local"])
        result, calls, *_ = self._run_smoke_bake_helper(case="objects", warm=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(calls), 2)

    def test_smoke_bake_build_filters_only_known_unselected_auxiliaries(self) -> None:
        for service in ("research-worker", "candidate-runner"):
            for warm in (False, True):
                with self.subTest(service=service, warm=warm):
                    result, calls, printed, work, imported, exported = self._run_smoke_bake_helper(case="auxiliary", service=service, warm=warm)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    value = calls[1]["printed"]
                    self.assertEqual(value["group"], {"default": {"targets": [service]}})
                    expected_target = {"context": "/fixture/context", "dockerfile": "/fixture/context/Dockerfile", "tags": [f"fixture/{service}:local"], "args": {"LAGRANGE_CODE_COMMIT": "0" * 40}, "labels": {"fixture": "preserved"}, "cache-to": [f"type=local,dest={exported}/{service},mode=max,ignore-error=true"], "output": ["type=docker"]}
                    if warm:
                        expected_target["cache-from"] = [f"type=local,src={imported}/{service}"]
                    self.assertEqual(value["target"], {service: expected_target})
                    argv = ["buildx", "bake", "--builder", "fixture-builder", "--file", f"{work}/build-{service}.bake.json", "--load", "--allow", f"fs.write={exported}/{service}"]
                    if warm:
                        argv += ["--allow", f"fs.read={imported}/{service}"]
                    self.assertEqual(calls[1]["argv"], argv + [service])
                    self.assertEqual(len(calls), 2)
                    self.assertEqual(json.loads(printed[f"build-{service}.bake.json"]), value)

    def test_smoke_bake_build_preserves_compose_2_38_local_load_output(self) -> None:
        for service in ("research-worker", "candidate-runner"):
            for warm in (False, True):
                with self.subTest(service=service, warm=warm):
                    result, calls, printed, work, imported, exported = self._run_smoke_bake_helper(case="compose-2.38", service=service, warm=warm)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    value = calls[1]["printed"]
                    self.assertEqual(value["group"], {"default": {"targets": [service]}})
                    expected_target = {"context": "/fixture/context", "dockerfile": "/fixture/context/Dockerfile", "tags": [f"fixture/{service}:local"], "args": {"LAGRANGE_CODE_COMMIT": "0" * 40}, "labels": {"fixture": "preserved"}, "cache-to": [f"type=local,dest={exported}/{service},mode=max,ignore-error=true"], "output": ["type=docker,load=true,push=false"]}
                    if warm:
                        expected_target["cache-from"] = [f"type=local,src={imported}/{service}"]
                    self.assertEqual(value["target"], {service: expected_target})
                    argv = ["buildx", "bake", "--builder", "fixture-builder", "--file", f"{work}/build-{service}.bake.json", "--load", "--allow", f"fs.write={exported}/{service}"]
                    if warm:
                        argv += ["--allow", f"fs.read={imported}/{service}"]
                    self.assertEqual(calls[1]["argv"], argv + [service])
                    self.assertEqual(len(calls), 2)
                    self.assertEqual(json.loads(printed[f"build-{service}.bake.json"]), value)

    def test_smoke_bake_build_rejects_unapproved_graph_paths_and_outputs(self) -> None:
        codes = {"malformed": "parse-or-type", "extra-target": "target-set", "extra-group": "default-group", "dependency": "target-fields", "target-context": "target-context", "bad-export": "target-export", "bad-import": "target-import", "unexpected-import": "target-import", "push": "target-output", "file-output": "target-output", "privilege": "target-fields", "bad-args": "target-mapping", "bad-override": "override-service", "wildcard": "cache-path", "auxiliary-group": "default-group", "other-rust": "target-set", "inherits": "target-fields", "target-stage": "target-stage", "bad-target": "target-fields", "bad-root": "parse-or-type", "duplicate": "duplicate-key"}
        codes.update({"docker-push": "target-output", "docker-dest": "target-output", "multiple-outputs": "target-output"})
        for case, code in codes.items():
            with self.subTest(case=case):
                result, calls, *_ = self._run_smoke_bake_helper(case=case, warm=case == "bad-import")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stderr.strip(), f"RESEARCH_WORKER_SMOKE: printed Bake definition rejected [{code}]")
                self.assertFalse(any(call["kind"] == "dkr" for call in calls))
        result, calls, *_ = self._run_smoke_bake_helper(service="unknown-service")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(calls, [])

    def test_smoke_bake_build_preserves_failures_and_local_fallback(self) -> None:
        for case, exit_code in (("print-failure", 41), ("bake-failure", 42)):
            result, calls, *_ = self._run_smoke_bake_helper(case=case)
            self.assertEqual(result.returncode, exit_code)
            self.assertEqual(len(calls), 1 if case == "print-failure" else 2)
            result, calls, *_ = self._run_smoke_bake_helper(case=case, sequence=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(any("candidate-runner" in call["argv"] for call in calls))
        result, calls, *_ = self._run_smoke_bake_helper(sequence=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([call["argv"][-1] for call in calls], ["research-worker", "research-worker", "candidate-runner", "candidate-runner"])
        for case, args in (("local", ["build", "research-worker"]), ("unavailable", ["build", "--builder", "fixture-builder", "research-worker"])):
            result, calls, *_ = self._run_smoke_bake_helper(case=case)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(calls, [{"kind": "rc", "argv": args}])

    def test_ci_runs_required_gates_and_disposable_data(self) -> None:
        path, ci = load_workflow("ci.yml")
        self.assertEqual(
            set(ci["jobs"]),
            {
                "policy",
                "format",
                "clippy",
                "web",
                "workspace-tests",
                "python-tests",
                "postgres-integration-validation",
                "paper-image-integration",
                "paper-lifecycle-fast",
                "paper-root-preflight",
                PAPER_D1_CACHE_JOB,
                R4_VERIFICATION_JOB,
                "required",
            },
        )
        text = path.read_text(encoding="utf-8")
        self.assertIn("scripts/ci/prepare_phase0.py --root data/phase0", text)
        self.assertIn("deploy/qa/qa-db.compose.yml up -d --wait", text)
        workspace_test_command = (
            "cargo test --workspace --locked --no-fail-fast "
            "--features kis-client/test-support"
        )
        self.assertIn(workspace_test_command, text)
        self.assertIn(
            "bash deploy/db/integration-validation/static-check.sh", text
        )
        self.assertIn(
            "bash deploy/db/integration-validation/validate.sh --self-test", text
        )
        self.assertIn("bash deploy/compose/candidate-static-check.sh", text)
        self.assertIn(
            'bash deploy/db/integration-validation/validate.sh --evidence-dir "$evidence_dir"',
            text,
        )
        self.assertIn(
            "cargo clippy --workspace --all-targets --all-features --locked -- -D warnings",
            text,
        )
        self.assertIn("cargo fmt --all -- --check", text)
        self.assertIn("CARGO_INCREMENTAL: '0'", text)
        expected_web_commands = [
            "npm ci", "npx playwright install --with-deps chromium",
            "npm run openapi:check --workspace @lagrange/api-server",
            "npm run lint --workspace @lagrange/web", "npm run typecheck --workspace @lagrange/web",
            "npm test --workspace @lagrange/web", "npm run build --workspace @lagrange/web",
            "bash scripts/qa/candidate-web-e2e.sh",
        ]
        web_commands = [line for line in command_lines(ci["jobs"]["web"])
                        if line in expected_web_commands or line.startswith("node scripts/qa/")]
        self.assertEqual(
            web_commands,
            [
                "npm ci",
                "npx playwright install --with-deps chromium",
                "npm run openapi:check --workspace @lagrange/api-server",
                "npm run lint --workspace @lagrange/web",
                "npm run typecheck --workspace @lagrange/web",
                "npm test --workspace @lagrange/web",
                'node scripts/qa/recommendation-poll-recovery-browser.mjs '
                '"/tmp/lagrange-recommendation-poll-${{ github.run_id }}-${{ github.run_attempt }}"',
                'node scripts/qa/recommendation-submit-lifetime-browser.mjs '
                '"/tmp/lagrange-recommendation-submit-${{ github.run_id }}-${{ github.run_attempt }}"',
                'node scripts/qa/daily-preference-lifetime-browser.mjs '
                '"/tmp/lagrange-daily-preference-${{ github.run_id }}-${{ github.run_attempt }}"',
                'node scripts/qa/stock-beta-membership-order-browser.mjs '
                '"/tmp/lagrange-membership-order-${{ github.run_id }}-${{ github.run_attempt }}"',
                "npm run build --workspace @lagrange/web",
                "bash scripts/qa/candidate-web-e2e.sh",
            ],
        )
        self.assertLess(
            web_commands.index("npx playwright install --with-deps chromium"),
            web_commands.index("npm test --workspace @lagrange/web"),
        )
        self.assertLess(
            web_commands.index("npx playwright install --with-deps chromium"),
            web_commands.index("bash scripts/qa/candidate-web-e2e.sh"),
        )
        playwright_step = next(
            step
            for step in ci["jobs"]["web"]["steps"]
            if "npx playwright install --with-deps chromium" in step.get("run", "").splitlines()
        )
        self.assertEqual(playwright_step.get("working-directory"), "apps/web")
        policy_steps = ci["jobs"]["policy"]["steps"]
        independent_fixtures = {
            "Verify daily backup files and failure ordering",
            "Verify daily encrypted full-schema isolated restore",
            "Verify installed backup version transition and recovery",
            "Verify pre-upgrade cold archive boundaries",
            "Verify pre-upgrade maintenance failure boundaries",
            "Verify pre-upgrade schema59 isolated recovery",
            "Verify whole-flow fixture and driver boundaries",
            "Verify whole-flow actual Docker inherited volume boundaries",
            "Verify legacy production operations fixtures",
        }
        fixture_steps = [
            step for step in policy_steps if step.get("name") in independent_fixtures
        ]
        self.assertEqual({step["name"] for step in fixture_steps}, independent_fixtures)
        for step in fixture_steps:
            self.assertEqual(step.get("if"), "${{ !cancelled() }}")
            self.assertNotIn("continue-on-error", step)
        transition_step = next(
            step for step in fixture_steps
            if step["name"] == "Verify installed backup version transition and recovery"
        )
        self.assertEqual(
            transition_step["run"],
            "sudo /usr/bin/python3 scripts/ops/production-backup-transition-self-test.py",
        )
        wholeflow = next(step for step in fixture_steps
                         if step["name"] == "Verify whole-flow fixture and driver boundaries")
        self.assertEqual(wholeflow["run"], "sudo /usr/bin/python3 scripts/ops/owner-beta-daily-wholeflow-fixture-self-test.py")
        lifecycle = next(step for step in policy_steps
                         if step.get("name") == "Verify whole-flow bounded lifecycle recording")
        self.assertEqual(lifecycle["run"], "python3 scripts/ops/owner-beta-daily-lifecycle-self-test.py")
        self.assertEqual(lifecycle.get("if"), "${{ !cancelled() }}")
        self.assertNotIn("continue-on-error", lifecycle)
        lifecycle_docker = next(step for step in policy_steps
                                if step.get("name") == "Verify whole-flow actual Docker lifecycle events")
        self.assertEqual(lifecycle_docker["run"], "sudo /usr/bin/python3 scripts/ops/owner-beta-daily-lifecycle-docker-self-test.py")
        self.assertEqual(lifecycle_docker.get("if"), "${{ !cancelled() }}")
        self.assertNotIn("continue-on-error", lifecycle_docker)
        for name, script in (
            ("Verify pre-upgrade cold archive boundaries", "production-preupgrade-recovery-self-test.py"),
            ("Verify pre-upgrade maintenance failure boundaries", "production-preupgrade-maintenance-self-test.py"),
            ("Verify pre-upgrade schema59 isolated recovery", "production-preupgrade-recovery-docker-self-test.py"),
        ):
            self.assertEqual(
                next(step["run"] for step in fixture_steps if step["name"] == name),
                "sudo /usr/bin/python3 scripts/ops/" + script,
            )
        setup_node = next(
            step
            for step in policy_steps
            if step.get("uses", "").startswith("actions/setup-node@")
        )
        self.assertEqual(setup_node.get("with", {}).get("node-version"), "24")
        self.assertIn(
            "python -m pip install --disable-pip-version-check --no-cache-dir "
            "pyarrow==25.0.0 uv==0.12.1",
            text,
        )
        workspace_commands = command_lines(ci["jobs"]["workspace-tests"])
        self.assertIn(
            "cargo test -p api-server --test http_owner_equity_v2_chart --locked",
            workspace_commands,
        )
        self.assertIn("uv sync --project nt --locked", workspace_commands)
        self.assertLess(
            workspace_commands.index("uv sync --project nt --locked"),
            workspace_commands.index(workspace_test_command),
        )
        self.assertEqual(
            workspace_commands.count(workspace_test_command),
            1,
            "the full workspace test gate must explicitly enable test-support",
        )
        intraday_harness = (
            ROOT / "crates/job-queue/tests/intraday_quotes_support/mod.rs"
        ).read_text(encoding="utf-8")
        qa_urls = re.findall(
            r'pub const QA_DATABASE_URL: &str = "([^"]+)";', intraday_harness
        )
        self.assertEqual(len(qa_urls), 1)
        workspace_env = ci["jobs"]["workspace-tests"]["env"]
        self.assertEqual(workspace_env["DATABASE_URL"], qa_urls[0])
        self.assertEqual(
            workspace_env["LAGRANGE_QA_DB_PORT"], str(urlsplit(qa_urls[0]).port)
        )
        postgres_job = ci["jobs"]["postgres-integration-validation"]
        self.assertEqual(postgres_job["timeout-minutes"], "90")
        self.assertEqual(postgres_job["runs-on"], "ubuntu-24.04")
        postgres_steps = postgres_job["steps"]
        postgres_step_ids = [step.get("id") for step in postgres_steps]
        self.assertLess(
            postgres_step_ids.index("postgres-validation"),
            postgres_step_ids.index("libfaketime"),
        )
        self.assertLess(
            postgres_step_ids.index("libfaketime"),
            postgres_step_ids.index("paper-sql"),
        )
        clock_install = next(
            step["run"] for step in postgres_steps if step.get("id") == "libfaketime"
        )
        self.assertIn("libfaketime=0.9.10-2.1", clock_install)
        paper_sql = next(
            step for step in postgres_steps if step.get("id") == "paper-sql"
        )
        self.assertIn(
            "python3 deploy/db/integration-validation/r5-paper-sql.py", paper_sql["run"]
        )
        self.assertIn('--clock-library "$CLOCK_LIBRARY"', paper_sql["run"])
        self.assertEqual(
            paper_sql["env"]["CLOCK_LIBRARY"], "${{ steps.libfaketime.outputs.path }}"
        )
        self.assertTrue(any(step.get("if") == "always()" for step in postgres_steps))
        self.assertTrue(any(step.get("if") == "failure()" for step in postgres_steps))
        postgres_commands = "\n".join(step.get("run", "") for step in postgres_steps)
        self.assertIn("evidence.json", postgres_commands)
        self.assertIn("tail -n 200", postgres_commands)

        required = ci["jobs"]["required"]
        self.assertEqual(
            set(required["needs"]),
            {
                "policy",
                "format",
                "clippy",
                "web",
                "workspace-tests",
                "python-tests",
                "postgres-integration-validation",
                "paper-image-integration",
                R4_VERIFICATION_JOB,
            },
        )
        self.assertEqual(
            required["steps"][0]["env"]["POSTGRES_VALIDATION_RESULT"],
            "${{ needs.postgres-integration-validation.result }}",
        )
        self.assertEqual(
            required["steps"][0]["env"]["WEB_RESULT"],
            "${{ needs.web.result }}",
        )
        self.assertEqual(
            required["steps"][0]["env"]["R4_VERIFICATION_BUILD_SELECTED"],
            R4_TRIGGER,
        )
        self.assertEqual(
            required["steps"][0]["env"]["R4_VERIFICATION_BUILD_RESULT"],
            "${{ needs.r4-verification-build.result }}",
        )
        qa_compose = (ROOT / "deploy" / "qa" / "qa-db.compose.yml").read_text(
            encoding="utf-8"
        )
        self.assertRegex(qa_compose, r"image:\s+postgres@sha256:[0-9a-f]{64}")
        self.assertIn(
            "127.0.0.1:${LAGRANGE_QA_DB_PORT:-55432}:5432", qa_compose
        )

    def test_required_validates_selected_and_unselected_r4_job_results(self) -> None:
        _, ci = load_workflow("ci.yml")
        required = ci["jobs"]["required"]
        self.assertEqual(required.get("if"), REQUIRED_EVENT_GUARD)
        run_script = required["steps"][0]["run"]
        base_env = {
            "PATH": os.defpath,
            "POLICY_RESULT": "success",
            "FORMAT_RESULT": "success",
            "CLIPPY_RESULT": "success",
            "WEB_RESULT": "success",
            "TEST_RESULT": "success",
            "PYTHON_TEST_RESULT": "success",
            "POSTGRES_VALIDATION_RESULT": "success",
            "PAPER_IMAGE_INTEGRATION_RESULT": "success",
            "PAPER_IMAGE_INTEGRATION_TOPIC_PUSH": "false",
        }
        cases = (
            ("true", "success", 0),
            ("false", "skipped", 0),
            ("true", "skipped", 1),
            ("true", "failure", 1),
            ("false", "success", 1),
            ("false", "failure", 1),
        )
        for selected, result, expected_code in cases:
            env = {
                **base_env,
                "R4_VERIFICATION_BUILD_SELECTED": selected,
                "R4_VERIFICATION_BUILD_RESULT": result,
            }
            with self.subTest(selected=selected, result=result):
                completed = subprocess.run(
                    ["bash", "--noprofile", "--norc", "-e", "-c", run_script],
                    capture_output=True,
                    text=True,
                    env=env,
                    timeout=5,
                    check=False,
                )
                self.assertEqual(completed.returncode, expected_code, completed.stderr)

    def test_verify_all_gates_have_ci_counterparts(self) -> None:
        # Every hard gate declared by scripts/verify-all.sh ("Every gate is a
        # hard gate") must have a counterpart somewhere in the CI workflows.
        # verify-all.sh itself is not wired into any workflow (running it
        # serially would re-run fmt/clippy/cargo-test and blow past CI's
        # per-job timeouts), so CI re-implements its gates piecemeal. That
        # split invites silent drift: a gate can be removed from ci.yml
        # without anyone noticing verify-all.sh still promises it.
        #
        # Each row pairs a marker unique to one verify-all.sh gate with the
        # CI text that provides equivalent coverage. If a CI step providing
        # that coverage is deleted, the corresponding assertIn fails.
        verify_all_path = ROOT / "scripts" / "verify-all.sh"
        verify_all = verify_all_path.read_text(encoding="utf-8")
        ci_path, _ = load_workflow("ci.yml")
        ci_text = ci_path.read_text(encoding="utf-8")

        gates = [
            ('bash "$root/scripts/check-pins.sh"', "bash scripts/check-pins.sh"),
            (
                "for lf in Cargo.lock package-lock.json; do",
                "for lf in Cargo.lock package-lock.json; do",
            ),
            (
                'bash "$root/scripts/validate-foundation.sh"',
                "bash scripts/validate-foundation.sh",
            ),
            ("cargo fmt --all -- --check", "cargo fmt --all -- --check"),
            (
                "cargo clippy --workspace --all-targets --all-features --locked -- -D warnings",
                "cargo clippy --workspace --all-targets --all-features --locked -- -D warnings",
            ),
            (
                "cargo test --workspace --locked --no-fail-fast --features kis-client/test-support",
                "cargo test --workspace --locked --no-fail-fast --features kis-client/test-support",
            ),
            (
                "npm run lint --workspaces --if-present",
                "npm run lint --workspace @lagrange/web",
            ),
            (
                "npm run typecheck --workspaces --if-present",
                "npm run typecheck --workspace @lagrange/web",
            ),
            ("npm test --workspaces --if-present", "npm test --workspace @lagrange/web"),
            ("uv run --project nt pytest -q", "uv run --project nt pytest -q"),
            (
                'bash "$root/scripts/backup/tests/test-validate-policy.sh"',
                "bash scripts/backup/tests/test-validate-policy.sh",
            ),
        ]

        # If a gate is added to (or removed from) verify-all.sh without a
        # matching update to the table above, the step count diverges and
        # this catches it before the per-gate assertions even run.
        step_count = len(re.findall(r'echo "\[\$step\]', verify_all))
        self.assertEqual(
            step_count,
            len(gates),
            "scripts/verify-all.sh gate count changed; update the gate/CI "
            "mapping in test_verify_all_gates_have_ci_counterparts",
        )

        for verify_marker, ci_marker in gates:
            self.assertIn(
                verify_marker,
                verify_all,
                f"gate marker no longer found in scripts/verify-all.sh: {verify_marker!r}",
            )
            self.assertIn(
                ci_marker,
                ci_text,
                "scripts/verify-all.sh gate has no CI counterpart "
                f"(missing from ci.yml): {ci_marker!r}",
            )

        powershell_path = ROOT / "scripts" / "verify-all.ps1"
        powershell_text = powershell_path.read_text(encoding="utf-8")
        rust_commands = (
            "cargo fmt --all -- --check",
            "cargo clippy --workspace --all-targets --all-features --locked -- -D warnings",
            "cargo test --workspace --locked --no-fail-fast --features kis-client/test-support",
        )
        for command in rust_commands:
            self.assertIn(command, verify_all, f"Rust command missing from verify-all.sh: {command}")
            self.assertIn(command, powershell_text, f"Rust command missing from verify-all.ps1: {command}")

    def test_smoke_runs_only_the_existing_functional_script(self) -> None:
        path, smoke = load_workflow("research-smoke.yml")
        self.assertEqual(set(smoke["jobs"]), {"research-smoke"})
        text = path.read_text(encoding="utf-8")
        self.assertIn("bash scripts/qa/research-worker-smoke.sh", text)
        self.assertNotIn("--static-only", text)

        script = (ROOT / "scripts" / "qa" / "research-worker-smoke.sh").read_text(
            encoding="utf-8"
        )
        for fixture in (
            'RANGE_RAW_BATCH_ID="${RANGE_RAW_BATCH_ID:-00000000-0000-0000-0000-000000000001}"',
            'BACKTEST_MIN_FREE_BYTES="${BACKTEST_MIN_FREE_BYTES:-1073741824}"',
            'BACKTEST_MAX_QUEUED_BACKTESTS="${BACKTEST_MAX_QUEUED_BACKTESTS:-1000}"',
            'BACKTEST_RECONCILE_GRACE_SECS="${BACKTEST_RECONCILE_GRACE_SECS:-900}"',
            'BACKTEST_RECONCILE_INTERVAL_SECS="${BACKTEST_RECONCILE_INTERVAL_SECS:-60}"',
        ):
            self.assertIn(fixture, script)
        powershell_script = (
            ROOT / "scripts" / "qa" / "research-worker-smoke.ps1"
        ).read_text(encoding="utf-8")
        self.assertIn(
            "$env:RANGE_RAW_BATCH_ID = '00000000-0000-0000-0000-000000000001'",
            powershell_script,
        )
        self.assertIn("provision-runtime-secrets.sh|runtime-static-check.sh", script)
        self.assertNotIn("README.md|.gitignore|*.example|*.sh", script)
        self.assertEqual(
            re.findall(r'^build_service_image ([^\n\\]+)', script, re.MULTILINE),
            ["research-worker ", "candidate-runner "],
        )
        self.assertIn("export COMPOSE_PARALLEL_LIMIT=1", script)
        self.assertIn("export CARGO_BUILD_JOBS=2", script)
        self.assertIn("candidate-runner --once", script)
        self.assertIn("candidate_feed_evidence", script)
        self.assertIn(
            '["dataset","recommendation","candidate","backtest","paper_view"]',
            script,
        )
        self.assertIn("manual_reference_evidence", script)
        self.assertIn("public.register_candidate_instrument(", script)
        self.assertIn("candidate_instrument_registration_state", script)
        self.assertLess(
            script.index("candidate_instrument_registration_state="),
            script.index("candidate_one_shot()"),
        )
        self.assertIn(
            "2|2|kospi200,kosdaq150|2|10|kospi200:5,kosdaq150:5",
            script,
        )
        function = script.split("schema_gate_must_pass() {", 1)[1].split("}", 1)[0]
        self.assertIn("schema_output=", function)
        self.assertNotIn(">/dev/null 2>&1", function)

        secret_setup = script.split("umask 077", 1)[1].split(
            "export LAGRANGE_RUNTIME_SECRET_DIR", 1
        )[0]
        self.assertIn(
            'find "$runtime_secret_root" -type f -exec chmod 0444 {} +',
            secret_setup,
        )
        self.assertIn("tr -d '\\r\\n'", secret_setup)
        self.assertIn(
            'schema_postgres_secret="$runtime_secret_root/research-schema-check/postgres_password"',
            script,
        )
        self.assertIn("ledger_state=", script)
        self.assertIn('if [ "$ledger_state" != "11" ]', script)
        self.assertIn("candidate_source_evidence()", script)
        self.assertIn("krx_kosdaq150_membership", script)
        self.assertIn("candidate_before=", script)
        self.assertIn("candidate_after=", script)
        self.assertIn("rc up -d --no-deps research-worker", script)

        migration_loop = script.split("while IFS= read -r migration; do", 1)[1].split(
            "done < <(", 1
        )[0]
        ledger_insert = next(
            line
            for line in migration_loop.splitlines()
            if '-c "INSERT INTO _sqlx_migrations' in line
        )
        self.assertIn("</dev/null", ledger_insert)

        for smoke_name in ("research-worker-smoke.sh", "research-worker-smoke.ps1"):
            smoke_text = (ROOT / "scripts" / "qa" / smoke_name).read_text(
                encoding="utf-8"
            )
            self.assertNotIn("provider=KRX/market=KR", smoke_text)
            self.assertIn("provider=krx/market=kr", smoke_text)
            self.assertNotIn("bool_and(c.source_batch_id = source.id)", smoke_text)
            self.assertIn("c.source_batch_id IS NOT NULL", smoke_text)
            self.assertIn("batch.source_batch_id = c.source_batch_id", smoke_text)
            self.assertIn("history.content_sha256 = c.content_sha256", smoke_text)
            if smoke_name.endswith(".sh"):
                self.assertIn(
                    'find /data/raw -xdev -path "$calendar_bootstrap" -prune -o -path "$action_supply" -prune -o -type d',
                    smoke_text,
                )
                self.assertIn(
                    'find /data/raw -xdev -path "$calendar_bootstrap" -prune -o -path "$action_supply" -prune -o -type f',
                    smoke_text,
                )
                self.assertIn("find /data/curated -xdev -type d", smoke_text)
                self.assertIn("find /data/curated -xdev -type f", smoke_text)
                self.assertIn(
                    "calendar_bootstrap=/data/raw/.calendar-bootstrap", smoke_text
                )
                self.assertIn(
                    'init_command.count("validate_claims") >= 3',
                    smoke_text,
                )
                self.assertIn("10001:10001:700", smoke_text)
                self.assertIn("10001:10001:600:1", smoke_text)
                for contract in (
                    "chown 10001:10001",
                    "chmod 0750",
                    "chmod 0640",
                    "chmod 0440",
                    "validator accepted an unpruned Raw init",
                    "validator accepted a symlink-following Raw init",
                    'sed \'s# -path "\\$\\$calendar_bootstrap" -prune -o##g\'',
                    'cmp -- "$calendar_before" "$calendar_after"',
                    "Raw init changed valid calendar metadata or bytes",
                    "idempotent Raw init changed valid calendar metadata or bytes",
                    "wrong directory mode",
                    "wrong claim mode",
                    "wrong directory owner",
                    "wrong claim owner",
                    "claim symlink",
                    "claim hardlink",
                    "unknown direct entry",
                    "nested direct entry",
                ):
                    self.assertIn(contract, smoke_text)
            else:
                self.assertIn('find /data/raw -xdev -path "$calendar_bootstrap" -prune -o -path "$action_supply" -prune -o -type ', smoke_text)
                self.assertIn("find -L /data/raw -xdev", smoke_text)
                self.assertIn(
                    "validator accepted a symlink-following Raw init", smoke_text
                )

    def test_candidate_static_check_uses_scoped_entitlement_fixture(self) -> None:
        script = (
            ROOT / "deploy" / "compose" / "candidate-static-check.sh"
        ).read_text(encoding="utf-8")
        compose = (ROOT / "deploy" / "compose" / "compose.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn('env_file="$root/deploy/compose/.env.example"', script)
        self.assertIn('docker compose --env-file "$env_file" -f "$compose" config --quiet', script)
        self.assertIn(
            "RESEARCH_ENTITLEMENT_SHA256=0000000000000000000000000000000000000000000000000000000000000000 \\",
            script,
        )
        self.assertIn(
            "${RESEARCH_ENTITLEMENT_SHA256:?RESEARCH_ENTITLEMENT_SHA256 must identify the exact active data-use contract hash}",
            compose,
        )

    def test_calendar_lock_probe_is_a_standalone_locked_qa_fixture(self) -> None:
        fixture = ROOT / "scripts" / "qa" / "calendar-lock-probe"
        manifest = (fixture / "Cargo.toml").read_text(encoding="utf-8")
        lockfile = (fixture / "Cargo.lock").read_text(encoding="utf-8")
        source = (fixture / "src" / "main.rs").read_text(encoding="utf-8")
        script = (ROOT / "scripts" / "qa" / "research-worker-smoke.sh").read_text(
            encoding="utf-8"
        )
        self.assertIn("[workspace]", manifest)
        self.assertIn('name = "calendar-lock-probe"', manifest)
        self.assertIn('name = "calendar-lock-probe"', lockfile)
        self.assertIn('domain = { path = "../../../crates/domain" }', manifest)
        self.assertIn(
            '#[path = "../../../../data-pipelines/collectors/src/calendar_claim.rs"]',
            source,
        )
        self.assertIn("CalendarDayLock::acquire", source)
        self.assertIn("cargo fetch --locked --manifest-path", script)
        self.assertIn("cargo build --locked --offline", script)
        self.assertIn(
            "--manifest-path /source/scripts/qa/calendar-lock-probe/Cargo.toml",
            script,
        )
        self.assertNotIn("cargo generate-lockfile", script)
        self.assertNotIn("/home/l1nnx/.cargo/registry", script)
        self.assertIn('cargo_home_volume="${probe_id}-cargo-home"', script)
        self.assertIn('cargo_target_volume="${probe_id}-cargo-target"', script)
        prep = script.split("# This preparation container", 1)[1].split(
            "calendar probe locked dependency preparation failed", 1
        )[0]
        self.assertIn("--network bridge", prep)
        self.assertIn(':/source:ro', prep)
        self.assertNotIn("/data/raw", prep)
        self.assertNotIn("/data/curated", prep)
        self.assertIn("CARGO_BUILD_JOBS=2 cargo fetch --locked --manifest-path Cargo.toml", prep)

        root_lock = tomllib.loads((ROOT / "Cargo.lock").read_text(encoding="utf-8"))
        fixture_lock = tomllib.loads(lockfile)
        root_registry_packages = {
            (package["name"], package["version"], package.get("source"))
            for package in root_lock["package"]
            if package.get("source", "").startswith("registry+")
        }
        fixture_registry_packages = {
            (package["name"], package["version"], package.get("source"))
            for package in fixture_lock["package"]
            if package.get("source", "").startswith("registry+")
        }
        self.assertFalse(fixture_registry_packages - root_registry_packages)

    def test_candidate_entitlement_hash_remains_required_in_production_compose(self) -> None:
        compose = (ROOT / "deploy" / "compose" / "compose.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("RESEARCH_ENTITLEMENT_SHA256: ${RESEARCH_ENTITLEMENT_SHA256:?", compose)


class PaperGenuineWorkflowTests(unittest.TestCase):
    def test_paper_build_timings_are_opt_in_and_scoped_to_full_manual_build(self):
        _, workflow = load_workflow("ci.yml")
        self.assertEqual(workflow["on"]["workflow_call"], {})
        timing_input = workflow["on"]["workflow_dispatch"]["inputs"]["paper_build_timings"]
        self.assertEqual({key: timing_input[key] for key in ("required", "default", "type")},
                         {"required": "false", "default": "false", "type": "boolean"})
        steps = workflow["jobs"]["paper-image-integration"]["steps"]
        build = next(row for row in steps if row.get("id") == "paper-images")
        summary = next(row for row in steps if row.get("id") == "paper-timing-summary")
        trigger = "github.event_name == 'workflow_dispatch' && inputs.paper_build_timings"
        self.assertEqual(build["env"]["PAPER_BUILD_TIMINGS"], "${{ " + trigger + " }}")
        self.assertEqual(summary["if"], "${{ (success() || failure()) && " + trigger + " }}")
        self.assertEqual(summary["env"], {"PAPER_TIMING_NONCE": "${{ steps.paper-images.outputs.timing_nonce }}"})
        self.assertLess(steps.index(build), steps.index(summary))
        for row in (build, summary):
            self.assertNotIn("continue-on-error", row)
        for job_id, job in workflow["jobs"].items():
            if job_id != "paper-image-integration":
                self.assertNotRegex(json.dumps(job), r"paper_build_timings|--paper-build-timings|timing_nonce")
        _, dev = load_workflow(DEV_WORKFLOW)
        self.assertNotRegex(json.dumps(dev), r"paper_build_timings|--paper-build-timings|timing_nonce")

    def test_paper_build_argv_and_exit_status_do_not_depend_on_diagnostic_output(self):
        _, workflow = load_workflow("ci.yml")
        steps = workflow["jobs"]["paper-image-integration"]["steps"]
        build = next(row["run"] for row in steps if row.get("id") == "paper-images")
        script = build.split("PAPER_FIXTURE_INPUTS=RETAINED_IN_JOB_PRIVATE_DIRECTORIES'\n", 1)[1].split(
            "\n# Safe source/image/producer digests", 1
        )[0]
        stub = 'sudo() { printf "%s\\n" "$@"; return "$FIXTURE_STATUS"; }\n'
        nonce = "a" * 32
        with tempfile.TemporaryDirectory() as directory:
            for selected, status, output_available in (
                ("false", 0, True), ("true", 0, True), ("true", 47, True), ("true", 0, False),
            ):
                with self.subTest(selected=selected, status=status, output_available=output_available):
                    output = Path(directory) / "output"
                    output.unlink(missing_ok=True)
                    result = subprocess.run(
                        ["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c",
                         stub + script + '\nprintf "continued\\n"\n'],
                        env={"PATH": os.defpath, "PAPER_BUILD_TIMINGS": selected,
                             "FIXTURE_STATUS": str(status), "nonce": nonce,
                             "GITHUB_OUTPUT": str(output if output_available else output / "unavailable"),
                             "source_root": "/test/source", "GITHUB_SHA": "b" * 40,
                             "state_root": "/test/state", "manifest_file": "/test/state/release-manifest",
                             "R5_PAPER_JOB_DEADLINE_NS": "12345"},
                        capture_output=True, text=True, timeout=5,
                    )
                    self.assertEqual(result.returncode, status)
                    self.assertEqual(result.stderr, "")
                    args = result.stdout.splitlines()
                    self.assertEqual(args[:2], ["/usr/bin/env", "-i"])
                    self.assertNotIn("PAPER_BUILD_TIMINGS", result.stdout)
                    self.assertEqual(args.count("--paper-build-timings"), int(selected == "true"))
                    self.assertEqual(args[-1] == "continued", status == 0)
                    expected = f"timing_nonce={nonce}\n" if selected == "true" and output_available else ""
                    self.assertEqual(output.read_text() if output.exists() else "", expected)

    def test_paper_timing_summary_only_publishes_the_bounded_private_report(self):
        _, workflow = load_workflow("ci.yml")
        steps = workflow["jobs"]["paper-image-integration"]["steps"]
        summary = next(row["run"] for row in steps if row.get("id") == "paper-timing-summary")
        nonce = os.urandom(16).hex()
        state = Path("/var/tmp") / ("lagrange-paper-fixture-build-" + nonce)
        state.mkdir(mode=0o700)
        self.addCleanup(shutil.rmtree, state)
        logs = state / "logs"
        logs.mkdir(mode=0o700)
        report = logs / "paper-build-timings.md"
        valid = "D1 api-server\nCargo elapsed_ms=123\n"

        def run_summary(output, marker=nonce):
            return subprocess.run(
                ["bash", "--noprofile", "--norc", "-e", "-o", "pipefail", "-c",
                 'sudo() { "$@"; }\n' + summary],
                env={"PATH": os.defpath, "GITHUB_STEP_SUMMARY": str(output), "PAPER_TIMING_NONCE": marker},
                capture_output=True, text=True, timeout=5,
            )

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "summary"
            for case, payload, mode, marker in (
                ("valid", valid.encode(), 0o600, nonce),
                ("missing", None, 0o600, nonce),
                ("wrong mode", valid.encode(), 0o644, nonce),
                ("bad marker", valid.encode(), 0o600, "../" + nonce),
                ("raw path", b"/private/SECRET_SENTINEL\n", 0o600, nonce),
                ("non-ASCII", b"\xff\n", 0o600, nonce),
                ("oversized", b"A" * 8192 + b"\n", 0o600, nonce),
            ):
                with self.subTest(case=case):
                    report.unlink(missing_ok=True)
                    output.unlink(missing_ok=True)
                    if payload is not None:
                        report.write_bytes(payload)
                        report.chmod(mode)
                    result = run_summary(output, marker)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stderr, "")
                    content = valid.rstrip("\n") if case == "valid" else "unavailable"
                    self.assertEqual(result.stdout, f"## Paper build timings\n\n```text\n{content}\n```\n")
                    self.assertEqual(output.read_text(), result.stdout)
            report.write_text(valid)
            result = run_summary(output / "unavailable")
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stderr, "")
            self.assertIn(valid, result.stdout)

    def test_image_job_checks_its_own_database_and_root_startup_before_build(self):
        _, workflow = load_workflow("ci.yml")
        steps = workflow["jobs"]["paper-image-integration"]["steps"]
        preload = next(row for row in steps if row.get("id") == "fixture-postgres-image")
        startup = next(row for row in steps if row.get("id") == "fixture-root-startup")
        build = next(row for row in steps if row.get("id") == "paper-images")
        self.assertLess(steps.index(preload), steps.index(startup))
        self.assertLess(steps.index(startup), steps.index(build))
        source = (ROOT / "scripts/ops/lib/owner-beta-paper-operations.py").read_text()
        pin = re.search(r'^POSTGRES_IMAGE = "([^"]+)"$', source, re.M).group(1)
        self.assertIn("--host unix:///var/run/docker.sock pull " + pin, preload["run"])
        self.assertIn("RootFixtureStartupTests.test_root_handoff_namespace_and_pinned_database_image",
                      startup["run"])
        self.assertIn("sudo /usr/bin/python3 -I -B", startup["run"])
        self.assertEqual(startup["timeout-minutes"], "5")
        for row in (preload, startup):
            self.assertNotIn("if", row)
            self.assertNotIn("continue-on-error", row)

    def test_paper_image_build_has_own_required_job_and_budget(self):
        _, workflow = load_workflow("ci.yml")
        job = workflow["jobs"]["paper-image-integration"]
        self.assertEqual(job["timeout-minutes"], "180")
        self.assertEqual(job["runs-on"], "ubuntu-24.04")
        self.assertEqual(job.get("if"), PAPER_TOPIC_PUSH_GUARD)
        self.assertNotIn("continue-on-error", job)
        self.assertNotIn("needs", job)
        steps = job["steps"]
        budget = next(row for row in steps if row.get("id") == "paper-budget")
        images = next(row for row in steps if row.get("id") == "paper-images")
        self.assertLess(steps.index(budget), steps.index(images))
        self.assertIn("observed_worker()", budget["run"])
        self.assertIn("180 * 60", budget["run"])
        self.assertIn("owner-beta-paper-genuine-fixture.py", images["run"])
        self.assertNotIn("r5-paper-sql.py", images["run"])
        pg = workflow["jobs"]["postgres-integration-validation"]
        pg_commands = "\n".join(row.get("run", "") for row in pg["steps"])
        self.assertIn("r5-paper-sql.py", pg_commands)
        self.assertNotIn("build-paper-fixture-images.sh", pg_commands)
        required = workflow["jobs"]["required"]
        self.assertIn("paper-image-integration", required["needs"])
        self.assertEqual(required["name"], TOPIC_REQUIRED_NAME)
        env = required["steps"][0]["env"]
        self.assertEqual(env["PAPER_IMAGE_INTEGRATION_RESULT"],
                         "${{ needs.paper-image-integration.result }}")
        self.assertEqual(env["PAPER_IMAGE_INTEGRATION_TOPIC_PUSH"],
                         "${{ " + TOPIC_PUSH_EXEMPTION + " }}")
        self.assertIn('test "$PAPER_IMAGE_INTEGRATION_RESULT" = success',
                      required["steps"][0]["run"])
        self.assertIn('test "$PAPER_IMAGE_INTEGRATION_RESULT" = skipped',
                      required["steps"][0]["run"])
        original = next(row["run"] for row in pg["steps"]
                        if row.get("id") == "postgres-validation")
        marker = "<<'PAPER_JOB_DEADLINE'\n"
        self.assertEqual(
            budget["run"].split(marker, 1)[1],
            original.split(marker, 1)[1].split("\nevidence_dir=", 1)[0].replace(
                "90 * 60", "180 * 60") + "\n",
        )
        for topic_push, accepted in ((False, "success"), (True, "skipped")):
            for outcome in ("success", "failure", "cancelled", "skipped", "neutral"):
                values = {name: "success" for name in env}
                values.update(
                    R4_VERIFICATION_BUILD_SELECTED="false",
                    R4_VERIFICATION_BUILD_RESULT="skipped",
                    PAPER_IMAGE_INTEGRATION_TOPIC_PUSH=str(topic_push).lower(),
                    PAPER_IMAGE_INTEGRATION_RESULT=outcome,
                )
                with self.subTest(topic_push=topic_push, outcome=outcome):
                    result = subprocess.run(
                        ["bash", "--noprofile", "--norc", "-e", "-c",
                         required["steps"][0]["run"]],
                        env={"PATH": os.defpath, **values},
                        capture_output=True, text=True, timeout=5,
                    )
                    self.assertEqual(result.returncode, 0 if outcome == accepted else 1)

        for normal_job_result in (
            "POLICY_RESULT",
            "FORMAT_RESULT",
            "CLIPPY_RESULT",
            "WEB_RESULT",
            "TEST_RESULT",
            "PYTHON_TEST_RESULT",
            "POSTGRES_VALIDATION_RESULT",
        ):
            values = {name: "success" for name in env}
            values.update(
                R4_VERIFICATION_BUILD_SELECTED="false",
                R4_VERIFICATION_BUILD_RESULT="skipped",
                PAPER_IMAGE_INTEGRATION_TOPIC_PUSH="true",
                PAPER_IMAGE_INTEGRATION_RESULT="skipped",
                **{normal_job_result: "failure"},
            )
            with self.subTest(topic_push=True, failed_job=normal_job_result):
                result = subprocess.run(
                    ["bash", "--noprofile", "--norc", "-e", "-c",
                     required["steps"][0]["run"]],
                    env={"PATH": os.defpath, **values},
                    capture_output=True, text=True, timeout=5,
                )
                self.assertEqual(result.returncode, 1)

    def test_develop_image_metadata_runs_after_build_with_no_runtime_authority(self):
        _, workflow = load_workflow("ci.yml")
        metadata = next(row for row in workflow["jobs"]["paper-image-integration"]["steps"]
                        if row.get("id") == "paper-build-evidence")
        summary = next(row for row in workflow["jobs"]["paper-image-integration"]["steps"]
                       if row.get("name") == "Summarize development Paper image build evidence")
        for command_part in (
            "python3 scripts/ci/build_version.py",
            '--stage dev --source-ref "$GITHUB_REF"',
            '--github-run-id "$GITHUB_RUN_ID"',
            '--github-run-attempt "$GITHUB_RUN_ATTEMPT"',
        ):
            self.assertIn(command_part, metadata["run"])
        self.assertIn('--expected-sha "$GITHUB_SHA"', metadata["run"])
        self.assertIn('--expected-run-id "$GITHUB_RUN_ID"', metadata["run"])
        self.assertIn('--expected-run-attempt "$GITHUB_RUN_ATTEMPT"', metadata["run"])
        self.assertEqual(
            summary["env"]["PAPER_GITHUB_ARTIFACT_SHA256"],
            "${{ steps.paper-image-upload.outputs.artifact-digest }}",
        )

    def deadline_namespace(self, job_id="postgres-integration-validation"):
        _, workflow = load_workflow("ci.yml")
        step_id = "postgres-validation" if job_id == "postgres-integration-validation" else "paper-budget"
        step = next(row for row in workflow["jobs"][job_id]["steps"]
                    if row.get("id") == step_id)
        source = step["run"].split("<<'PAPER_JOB_DEADLINE'\n", 1)[1].split("\nPAPER_JOB_DEADLINE", 1)[0]
        namespace = {"__name__": "fixture_deadline_unit"}
        exec(compile(source, "hosted deadline", "exec"), namespace)
        return namespace

    def test_cold_image_budget_is_allocated_upfront_without_phase_renewal(self):
        pg = self.deadline_namespace()["worker_deadline"]
        image = self.deadline_namespace("paper-image-integration")["worker_deadline"]
        first = (10000, 100, 700_000_000_000, 500_000_000_000)
        later = (10000, 100, 900_000_000_000, 700_000_000_000)
        self.assertEqual(image(*first) - pg(*first), 90 * 60 * 1_000_000_000)
        self.assertEqual(image(*first), image(*later))
        self.assertEqual(image(*first) - first[3], (10800 - 600 - 1) * 1_000_000_000)

    def test_elapsed_setup_and_sql_never_receive_a_fresh_job_budget(self):
        deadline = self.deadline_namespace()["worker_deadline"]
        # Explicit synthetic kernel-clock samples; no actual hosted clock proof.
        first = deadline(10000, 100, 700_000_000_000, 500_000_000_000)
        later = deadline(10000, 100, 900_000_000_000, 700_000_000_000)
        self.assertEqual(first, later)
        self.assertEqual(first - 500_000_000_000, (5400 - 600 - 1) * 1_000_000_000)
        for values in ((0, 100, 700, 500), (100, 0, 700, 500),
                       (100000, 100, 700_000_000_000, 500_000_000_000),
                       (100, 100, 5300_000_000_000, 5100_000_000_000)):
            with self.subTest(values=values), self.assertRaises(ValueError):
                deadline(*values)

    def test_worker_ancestry_is_observed_and_missing_or_cyclic_identity_refuses(self):
        ns = self.deadline_namespace()
        records = {20: (10, 123), 10: (1, 10000)}
        class ProcPath(type(Path())):
            def read_text(self):
                parent, start = records[int(self.parent.name)]
                fields = ["S", str(parent)] + ["0"] * 17 + [str(start)]
                return "0 (fixture process) " + " ".join(fields)
        class ProcOS:
            @staticmethod
            def getppid():
                return 20
            @staticmethod
            def readlink(path):
                return "/runner/Runner.Worker" if path.parent.name == "10" else "/bin/bash"
        ns["Path"], ns["os"] = ProcPath, ProcOS
        self.assertEqual(ns["observed_worker"](), 10000)
        records[20] = (20, 123)
        with self.assertRaises(ValueError):
            ns["observed_worker"]()
        records[20] = (10, 123)
        ProcOS.readlink = staticmethod(lambda path: "/bin/bash")
        with self.assertRaises(ValueError):
            ns["observed_worker"]()

    def test_image_evidence_prints_only_closed_digest_fields(self):
        _, workflow = load_workflow("ci.yml")
        step = next(row for row in workflow["jobs"]["paper-image-integration"]["steps"]
                    if row.get("id") == "paper-images")
        self.assertEqual(step["shell"], "bash")
        self.assertIn("<<'PAPER_IMAGE_EVIDENCE' | tee \"$RUNNER_TEMP/paper-image-evidence.json\"",
                      step["run"])
        source = step["run"].split("<<'PAPER_IMAGE_EVIDENCE'", 1)[1].split("\n", 1)[1].split(
            "\nPAPER_IMAGE_EVIDENCE", 1
        )[0]
        sentinel, commit = "PRIVATE_ENV_MUST_NOT_PRINT", "a" * 40
        digest_keys = ("artifact_json_sha256", "complete_sha256", "receipt_pair_sha256",
                       "compile_env_sha256", "elf_sha256")
        # Synthetic printer inputs establish redaction, never producer authority.
        value = {"format": "lagrange-paper-fixture-image-checks-v1", "source_commit": commit,
                 "services": [{"service": "fixture-" + str(i), "image_id": "sha256:" + "b" * 64,
                               "revision": commit, "image_ref": sentinel} for i in range(13)],
                 "producer_receipt_evidence": [dict(recipe=recipe, bin="fixture-bin", source_commit=commit,
                      elf_bytes=4, compile_env={"SECRET": sentinel}, **{key: "c" * 64 for key in digest_keys})
                      for recipe in ("D1", "D7", "D8")],
                 "resource_observations": [{"unprinted": sentinel}],
                 "cleanup": {"helper_server": "reaped", "ephemeral_buildx_builder": "removed-and-verified-absent"},
                 "runtime_authority": "none", "unknown": sentinel}
        with tempfile.TemporaryDirectory(prefix="image evidence ") as directory:
            path = Path(directory) / "checks.json"
            path.write_text(json.dumps(value))
            result = subprocess.run([sys.executable, "-", str(path)], input=source, text=True,
                                    capture_output=True, timeout=5)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(sentinel, result.stdout + result.stderr)
            printed = json.loads(result.stdout)
            self.assertEqual(len(printed["services"]), 13)
            self.assertEqual(printed["resource_observation_count"], 1)
            value["cleanup"]["unknown"] = sentinel
            path.write_text(json.dumps(value))
            result = subprocess.run([sys.executable, "-", str(path)], input=source, text=True,
                                    capture_output=True, timeout=5)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(sentinel, result.stdout + result.stderr)

    def test_existing_required_pg_block_runs_both_real_callers_without_optional_success(self):
        _, workflow = load_workflow("ci.yml")
        pg = workflow["jobs"]["postgres-integration-validation"]
        self.assertEqual(len(pg["steps"]), 16)
        sql = next(row for row in pg["steps"] if row.get("id") == "paper-sql")
        self.assertIn('[ "$status" -eq 0 ] || exit "$status"', sql["run"])
        job = workflow["jobs"]["paper-image-integration"]
        self.assertEqual(job["timeout-minutes"], "180")
        step = next(row for row in job["steps"] if row.get("id") == "paper-images")
        self.assertNotIn("if", step)
        self.assertNotIn("continue-on-error", step)
        script = step["run"]
        self.assertLess(script.index("build-paper-fixture-images.sh"),
                        script.index("owner-beta-paper-genuine-fixture.py"))
        self.assertEqual(script.count('--deadline-monotonic-ns "$R5_PAPER_JOB_DEADLINE_NS"'), 2)
        self.assertNotIn("|| true", script)
        self.assertNotIn("rm -rf", script)
        self.assertNotIn("COMPONENT_ONLY", script)
        self.assertIn('"producer_receipt_evidence": receipts', script)
        self.assertNotIn('"compile_env":', script)
        for block in (step["run"], next(row["run"] for row in job["steps"]
                                       if row.get("id") == "paper-budget"), sql["run"]):
            parsed = subprocess.run(["bash", "-n"], input=block, text=True,
                                    capture_output=True, timeout=5)
            self.assertEqual(parsed.returncode, 0, parsed.stderr)

    def test_lifecycle_fast_job_is_an_explicit_subset_outside_required(self):
        _, workflow = load_workflow("ci.yml")
        full = workflow["jobs"]["paper-image-integration"]
        fast = workflow["jobs"]["paper-lifecycle-fast"]
        self.assertEqual(fast["runs-on"], "ubuntu-24.04")
        self.assertEqual(fast["timeout-minutes"], "120")
        self.assertEqual(fast["env"], full["env"])
        self.assertEqual(fast.get("if"), PAPER_TOPIC_PUSH_GUARD)
        for key in ("needs", "continue-on-error", "permissions", "strategy"):
            self.assertNotIn(key, fast)
        required = workflow["jobs"]["required"]
        self.assertNotIn("paper-lifecycle-fast", required["needs"])
        self.assertNotIn("paper-lifecycle-fast", json.dumps(required))
        # The release gate never carries the subset flag, or any argparse prefix of it.
        for step in full["steps"]:
            self.assertNotIn("--lifecycle", step.get("run", ""))
            self.assertNotIn("lifecycle-subset", step.get("run", ""))
        fast_ids = [row.get("id") for row in fast["steps"]]
        full_ids = [row.get("id") for row in full["steps"]
                    if not (row.get("id") or "").startswith("paper-d1-cache-")]
        self.assertEqual(fast_ids, full_ids[:len(fast_ids)])
        self.assertEqual(full_ids[len(fast_ids):], [
            "paper-timing-summary", "paper-build-evidence", "paper-image-upload", None,
        ])
        by_id = lambda job, step_id: next(row for row in job["steps"] if row.get("id") == step_id)
        for step_id in ("rust-install", "fixture-paper-consumer-render",
                        "fixture-postgres-image", "fixture-root-startup"):
            self.assertEqual(by_id(fast, step_id), by_id(full, step_id))
        marker = "<<'PAPER_JOB_DEADLINE'\n"
        self.assertEqual(
            by_id(fast, "paper-budget")["run"].split(marker, 1)[1],
            by_id(full, "paper-budget")["run"].split(marker, 1)[1].replace("180 * 60", "120 * 60"),
        )
        fast_run, full_run = by_id(fast, "paper-images")["run"], by_id(full, "paper-images")["run"]
        for row in (by_id(fast, "paper-images"),):
            self.assertNotIn("if", row)
            self.assertNotIn("continue-on-error", row)
        self.assertEqual(fast_run.count("--lifecycle-subset"), 1)
        self.assertIn('--deadline-monotonic-ns "$R5_PAPER_JOB_DEADLINE_NS" --lifecycle-subset\n',
                      fast_run)
        def build(run):
            return run.split("sudo /usr/bin/env -i PATH=", 1)[1].split("\n#", 1)[0]

        self.assertEqual(build(fast_run).replace(" --lifecycle-subset", ""),
                         build(full_run).replace(' "${timing_args[@]}" "${cache_args[@]}"', ""))
        # argparse accepts unambiguous prefixes, so pin the full job's exact option set.
        options = lambda run: re.findall(r"(?<![\w-])--[a-z][a-z-]*",
                                         build(run).split('build-paper-fixture-images.sh"', 1)[1])
        original = ["--source-root", "--commit", "--state-root", "--manifest-file",
                    "--deadline-monotonic-ns"]
        self.assertEqual(options(full_run), original)
        self.assertEqual(options(fast_run), original + ["--lifecycle-subset"])
        self.assertEqual(fast_run.rsplit("\nPAPER_SUBSET_EVIDENCE\n", 1)[1],
                         full_run.rsplit("\nPAPER_IMAGE_EVIDENCE\n", 1)[1].split(
                             '\nif [ "${PAPER_D1_CACHE_ENABLED:-}"', 1
                         )[0] + "\n")
        self.assertEqual(fast_run.split("\necho 'PAPER_FIXTURE_INPUTS", 1)[0],
                         full_run.split("\n# Retain producer originals", 1)[0])
        self.assertLess(fast_run.index("build-paper-fixture-images.sh"),
                        fast_run.index("<<'PAPER_SUBSET_EVIDENCE'"))
        self.assertLess(fast_run.index("<<'PAPER_SUBSET_EVIDENCE'"),
                        fast_run.index("owner-beta-paper-genuine-fixture.py"))
        self.assertNotIn("PAPER_IMAGE_EVIDENCE", fast_run)
        self.assertNotIn("|| true", fast_run)
        self.assertNotIn("rm -rf", fast_run)
        parsed = subprocess.run(["bash", "-n"], input=fast_run, text=True,
                                capture_output=True, timeout=5)
        self.assertEqual(parsed.returncode, 0, parsed.stderr)

    def test_root_preflight_job_is_an_isolated_non_blocking_prefix(self):
        _, workflow = load_workflow("ci.yml")
        full = workflow["jobs"]["paper-image-integration"]
        job = workflow["jobs"]["paper-root-preflight"]
        self.assertEqual(job["timeout-minutes"], "15")
        self.assertEqual(job.get("if"), PAPER_TOPIC_PUSH_GUARD)
        self.assertNotIn("paper-root-preflight", workflow["jobs"]["required"]["needs"])
        self.assertEqual(len(job["steps"]), 5)
        by_id = lambda row_job, step_id: next(
            row for row in row_job["steps"] if row.get("id") == step_id)
        for step_id in ("fixture-root-startup", "fixture-postgres-image"):
            self.assertEqual(by_id(job, step_id)["run"], by_id(full, step_id)["run"])
        for row in job["steps"]:
            self.assertNotIn("build-paper-fixture-images", row.get("run", ""))
            self.assertNotIn("owner-beta-paper-genuine-fixture.py", row.get("run", ""))

    def test_lifecycle_fast_budget_is_two_hours_from_the_same_origin(self):
        image = self.deadline_namespace("paper-image-integration")["worker_deadline"]
        fast = self.deadline_namespace("paper-lifecycle-fast")["worker_deadline"]
        first = (10000, 100, 700_000_000_000, 500_000_000_000)
        later = (10000, 100, 900_000_000_000, 700_000_000_000)
        self.assertEqual(image(*first) - fast(*first), 60 * 60 * 1_000_000_000)
        self.assertEqual(fast(*first), fast(*later))
        self.assertEqual(fast(*first) - first[3], (7200 - 600 - 1) * 1_000_000_000)

    def evidence_source(self, job_id, delimiter):
        _, workflow = load_workflow("ci.yml")
        step = next(row for row in workflow["jobs"][job_id]["steps"] if row.get("id") == "paper-images")
        return step["run"].split(f"<<'{delimiter}'", 1)[1].split("\n", 1)[1].split(
            f"\n{delimiter}", 1
        )[0]

    def run_evidence(self, source, value):
        with tempfile.TemporaryDirectory(prefix="subset evidence ") as directory:
            path = Path(directory) / "checks.json"
            path.write_text(json.dumps(value))
            return subprocess.run([sys.executable, "-", str(path)], input=source, text=True,
                                  capture_output=True, timeout=5)

    def test_subset_and_full_evidence_checks_refuse_each_other(self):
        subset_check = self.evidence_source("paper-lifecycle-fast", "PAPER_SUBSET_EVIDENCE")
        full_check = self.evidence_source("paper-image-integration", "PAPER_IMAGE_EVIDENCE")
        sentinel, commit = "PRIVATE_ENV_MUST_NOT_PRINT", "a" * 40
        services = ["db-role-bootstrap", "db-migrate", "api-server", "web", "research-worker",
                    "recommendation-runner", "candidate-runner", "owner-beta-runner",
                    "owner-equity-v2-runner", "nt-backtest-worker-1", "nt-backtest-worker-2",
                    "paper-scheduler", "owner-beta-simulation-runner"]
        built = ("api-server", "paper-scheduler")
        placeholder = "sha256:" + "a" * 64
        digest_keys = ("artifact_json_sha256", "complete_sha256", "receipt_pair_sha256",
                       "compile_env_sha256", "elf_sha256")

        def receipt(recipe, bin_name):
            return dict(recipe=recipe, bin=bin_name, source_commit=commit, elf_bytes=4,
                        compile_env={"SECRET": sentinel}, **{key: "c" * 64 for key in digest_keys})

        def checks(*, subset):
            value = {
                "format": "lagrange-paper-fixture-image-checks-v1", "source_commit": commit,
                "services": [{"service": service, "revision": commit, "image_ref": sentinel,
                              "image_id": (placeholder if subset and service not in built
                                           else "sha256:" + f"{index + 1:064x}")}
                             for index, service in enumerate(services)],
                "producer_receipt_evidence": [receipt("D1", "api-server"),
                    receipt("D7", "paper-runner"), receipt("D7", "owner-beta-paper-ops-native")],
                "resource_observations": [{"unprinted": sentinel}],
                "cleanup": {"helper_server": "reaped",
                            "ephemeral_buildx_builder": "removed-and-verified-absent"},
                "runtime_authority": "none", "unknown": sentinel,
            }
            if subset:
                value["mode"] = "lifecycle-subset"
                value["placeholder_services"] = [s for s in services if s not in built]
            else:
                value["producer_receipt_evidence"].append(
                    receipt("D8", "owner-beta-simulation-runner"))
            return value

        result = self.run_evidence(subset_check, checks(subset=True))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn(sentinel, result.stdout + result.stderr)
        printed = json.loads(result.stdout)
        self.assertEqual(printed["mode"], "lifecycle-subset")
        self.assertEqual([row["service"] for row in printed["built_services"]], list(built))
        self.assertEqual(len(printed["placeholder_services"]), 11)
        self.assertEqual(self.run_evidence(full_check, checks(subset=False)).returncode, 0)
        # Each check refuses the other's evidence file.
        for source, value in ((subset_check, checks(subset=False)),
                              (full_check, checks(subset=True))):
            result = self.run_evidence(source, value)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn(sentinel, result.stdout + result.stderr)
        mutations = {
            "built image is a placeholder": lambda v: v["services"][2].update(image_id=placeholder),
            "skipped image is real": lambda v: v["services"][0].update(image_id="sha256:" + "b" * 64),
            "placeholder list short": lambda v: v["placeholder_services"].pop(),
            "missing D7 receipt": lambda v: v["producer_receipt_evidence"].pop(),
            "extra D8 receipt": lambda v: v["producer_receipt_evidence"].append(
                receipt("D8", "owner-beta-simulation-runner")),
            "wrong mode": lambda v: v.update(mode="full"),
            "service order": lambda v: v["services"].reverse(),
        }
        for name, mutate in mutations.items():
            value = checks(subset=True)
            mutate(value)
            with self.subTest(mutation=name):
                result = self.run_evidence(subset_check, value)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn(sentinel, result.stdout + result.stderr)


class PaperLifecycleDevWorkflowTests(unittest.TestCase):
    """The dispatch-only dev loop: an iteration aid whose result is never a genuine pass."""
    FIXTURE_ENV = ("sudo /usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=/root LC_ALL=C LANG=C \\\n"
                   "  PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -B \\\n")
    SERVICES = ["db-role-bootstrap", "db-migrate", "api-server", "web", "research-worker",
                "recommendation-runner", "candidate-runner", "owner-beta-runner",
                "owner-equity-v2-runner", "nt-backtest-worker-1", "nt-backtest-worker-2",
                "paper-scheduler", "owner-beta-simulation-runner"]

    def setUp(self) -> None:
        _, self.workflow = load_workflow(DEV_WORKFLOW)
        _, self.ci = load_workflow("ci.yml")

    def step(self, job_id: str, step_id: str, workflow: dict | None = None) -> dict:
        jobs = (workflow or self.workflow)["jobs"]
        return next(row for row in jobs[job_id]["steps"] if row.get("id") == step_id)

    def test_dispatch_only_with_one_input_and_two_exclusive_jobs(self) -> None:
        workflow = self.workflow
        inputs = workflow["on"]["workflow_dispatch"]["inputs"]
        self.assertEqual(workflow["on"], {"workflow_dispatch": {"inputs": {"image_commit": {
            "description": inputs["image_commit"]["description"],
            "required": "false", "default": "", "type": "string"}}}})
        self.assertEqual(workflow["permissions"], {"contents": "read"})
        self.assertEqual(workflow["concurrency"], {
            "group": "paper-lifecycle-dev-${{ github.ref }}-${{ inputs.image_commit == '' && 'build' || 'reuse' }}",
            "cancel-in-progress": "true"})
        self.assertNotIn("env", workflow)
        self.assertEqual(set(workflow["jobs"]), {"build-images", "run-fixture"})
        build, reuse = workflow["jobs"]["build-images"], workflow["jobs"]["run-fixture"]
        self.assertEqual(build["if"], "inputs.image_commit == ''")
        self.assertEqual(reuse["if"], "inputs.image_commit != ''")
        for job, timeout in ((build, "90"), (reuse, "30")):
            self.assertEqual(job["runs-on"], "ubuntu-24.04")
            self.assertEqual(job["timeout-minutes"], timeout)
            for key in ("needs", "continue-on-error", "strategy", "services", "container"):
                self.assertNotIn(key, job)
            for row in job["steps"]:
                # Inputs reach scripts only through step env, never by expression substitution.
                self.assertNotIn("${{", row.get("run", ""))
                if "run" in row:
                    self.assertNotIn("if", row)
                    self.assertNotIn("continue-on-error", row)
        self.assertNotIn("permissions", build)
        self.assertEqual(reuse["permissions"], {"contents": "read", "actions": "read"})
        for row in reuse["steps"]:
            if "IMAGE_COMMIT" in row.get("run", ""):
                self.assertEqual(row["env"]["IMAGE_COMMIT"], "${{ inputs.image_commit }}")

    def test_dev_flag_runs_only_in_run_fixture(self) -> None:
        found = []
        for path in sorted(WORKFLOWS.glob("*.y*ml")):
            _, workflow = load_workflow(path.name)
            for job_id, job in workflow["jobs"].items():
                for row in job.get("steps", []):
                    if "--dev-code-overlay" in row.get("run", ""):
                        found.append((path.name, job_id, row.get("id"),
                                      row["run"].count("--dev-code-overlay")))
        self.assertEqual(found, [(DEV_WORKFLOW, "run-fixture", "dev-fixture", 1)])
        self.assertNotIn("dev-code-overlay", (WORKFLOWS / "ci.yml").read_text(encoding="utf-8"))
        for row in self.workflow["jobs"]["build-images"]["steps"]:
            self.assertNotIn("--dev", row.get("run", ""))
        run = self.step("run-fixture", "dev-fixture")["run"]
        self.assertIn(self.FIXTURE_ENV + '  "$R5_PAPER_CODE_ROOT/scripts/ops/owner-beta-paper-genuine-fixture.py" \\\n'
                      '  --source-root "$R5_PAPER_SOURCE_ROOT" --commit "$IMAGE_COMMIT" \\\n', run)
        options = re.findall(r"(?<![\w-])--[a-z][a-z-]*",
                             run.split('owner-beta-paper-genuine-fixture.py"', 1)[1])
        self.assertEqual(options, ["--source-root", "--commit", "--manifest-file",
                                   "--deadline-monotonic-ns", "--dev-code-overlay"])
        self.assertTrue(run.endswith("--dev-code-overlay\n"))
        self.assertTrue(run.startswith("set -euo pipefail\n"))

    def test_build_images_is_the_fast_job_split_around_the_stored_artifact(self) -> None:
        fast = self.ci["jobs"]["paper-lifecycle-fast"]
        build = self.workflow["jobs"]["build-images"]
        self.assertEqual(build["env"], fast["env"])
        self.assertEqual([row.get("id") for row in build["steps"]],
                         [None, "rust-install", None, "paper-budget", "fixture-postgres-image",
                          "paper-images", "paper-dev-images", "paper-dev-upload", "paper-fixture"])
        self.assertEqual(build["steps"][0], fast["steps"][0])
        self.assertEqual(build["steps"][2], fast["steps"][2])
        for step_id in ("rust-install", "fixture-postgres-image"):
            self.assertEqual(self.step("build-images", step_id),
                             self.step("paper-lifecycle-fast", step_id, self.ci))
        marker = "<<'PAPER_JOB_DEADLINE'\n"
        fast_budget = self.step("paper-lifecycle-fast", "paper-budget", self.ci)
        for job_id, minutes in (("build-images", "90"), ("run-fixture", "30")):
            budget = self.step(job_id, "paper-budget")
            self.assertEqual(budget["name"], fast_budget["name"])
            self.assertEqual(budget["run"], fast_budget["run"].replace("120 * 60", minutes + " * 60"))
            self.assertEqual(budget["run"].count(minutes + " * 60"), 1)
            self.assertIn(marker, budget["run"])
        fast_run = self.step("paper-lifecycle-fast", "paper-images", self.ci)["run"]
        fixture_at = fast_run.index(self.FIXTURE_ENV)
        fast_build, fast_fixture = fast_run[:fixture_at], fast_run[fixture_at:]
        images = self.step("build-images", "paper-images")["run"]
        self.assertTrue(images.startswith(fast_build))
        self.assertEqual(images[len(fast_build):],
                         "printf 'R5_PAPER_SOURCE_ROOT=%s\\nR5_PAPER_STATE_ROOT=%s\\nR5_PAPER_MANIFEST_FILE=%s\\n' \\\n"
                         "  \"$source_root\" \"$state_root\" \"$manifest_file\" >>\"$GITHUB_ENV\"\n")
        self.assertEqual(images.count("--lifecycle-subset"), 1)
        self.assertIn("<<'PAPER_SUBSET_EVIDENCE'", images)
        self.assertNotIn("owner-beta-paper-genuine-fixture.py", images)
        fixture = self.step("build-images", "paper-fixture")["run"]
        self.assertEqual(fixture, ': "${R5_PAPER_JOB_DEADLINE_NS:?missing job deadline}"\n'
                         'source_root="${R5_PAPER_SOURCE_ROOT:?missing source root}"\n'
                         'manifest_file="${R5_PAPER_MANIFEST_FILE:?missing manifest}"\n' + fast_fixture)
        save = self.step("build-images", "paper-dev-images")["run"]
        self.assertTrue(save.startswith("set -euo pipefail\n"))
        self.assertNotIn("chmod", save)
        self.assertNotIn("rm ", save)
        self.assertIn('"$R5_PAPER_MANIFEST_FILE" "$output/release-manifest"', save)
        self.assertIn('"$R5_PAPER_STATE_ROOT/checks.json" "$output/checks.json"', save)
        self.assertEqual(save.count("sudo install -m 0644 -o \"$(id -u)\" -g \"$(id -g)\" -- "), 2)
        self.assertIn('docker --host unix:///var/run/docker.sock save \\\n'
                      '  "lagrange-station-api-server:$GITHUB_SHA" "lagrange-station-paper-scheduler:$GITHUB_SHA" |\n'
                      '  zstd -q -T0 -3 -o "$output/images.tar.zst"\n', save)
        for block in (images, fixture, save):
            parsed = subprocess.run(["bash", "-n"], input=block, text=True, capture_output=True, timeout=5)
            self.assertEqual(parsed.returncode, 0, parsed.stderr)

    def test_dev_budget_follows_the_job_timeouts_from_the_same_origin(self) -> None:
        def worker_deadline(job_id):
            source = self.step(job_id, "paper-budget")["run"].split(
                "<<'PAPER_JOB_DEADLINE'\n", 1)[1].split("\nPAPER_JOB_DEADLINE", 1)[0]
            namespace = {"__name__": "dev_deadline_unit"}
            exec(compile(source, "dev deadline", "exec"), namespace)
            return namespace["worker_deadline"]
        first = (10000, 100, 700_000_000_000, 500_000_000_000)
        later = (10000, 100, 900_000_000_000, 700_000_000_000)
        for job_id, seconds in (("build-images", 5400), ("run-fixture", 1800)):
            deadline = worker_deadline(job_id)
            self.assertEqual(deadline(*first), deadline(*later))
            self.assertEqual(deadline(*first) - first[3], (seconds - 600 - 1) * 1_000_000_000)

    def test_run_fixture_steps_prepare_private_inputs_like_the_fast_job(self) -> None:
        job = self.workflow["jobs"]["run-fixture"]
        self.assertEqual([row.get("id") for row in job["steps"]],
                         [None, "dev-path-guard", "paper-budget", "fixture-postgres-image",
                          "dev-images-download", "dev-images-load", "dev-manifest", "dev-trees",
                          "dev-fixture"])
        self.assertEqual(job["steps"][0], {
            "uses": "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
            "with": {"fetch-depth": "0", "persist-credentials": "false"}})
        self.assertEqual(self.step("run-fixture", "fixture-postgres-image"),
                         self.step("paper-lifecycle-fast", "fixture-postgres-image", self.ci))
        for row in job["steps"][1:]:
            if row.get("id") not in ("paper-budget", "fixture-postgres-image"):
                self.assertTrue(row["run"].startswith("set -euo pipefail\n"), row.get("id"))
        download = self.step("run-fixture", "dev-images-download")
        self.assertEqual(download["env"], {"GH_TOKEN": "${{ github.token }}",
                                           "IMAGE_COMMIT": "${{ inputs.image_commit }}"})
        load = self.step("run-fixture", "dev-images-load")["run"]
        self.assertIn("{{.Id}}", load)
        self.assertIn('{{index .Config.Labels "org.opencontainers.image.revision"}}', load)
        manifest = self.step("run-fixture", "dev-manifest")["run"]
        self.assertIn('state_root="/var/tmp/lagrange-paper-fixture-build-$nonce"', manifest)
        self.assertIn('sudo mkdir -m 0700 -- "$state_root"', manifest)
        self.assertIn('sudo install -m 0600 -o 0 -g 0 -- "$R5_DEV_IMAGES_DIR/release-manifest" "$manifest_file"',
                      manifest)
        trees = self.step("run-fixture", "dev-trees")["run"]
        fast_run = self.step("paper-lifecycle-fast", "paper-images", self.ci)["run"]
        for line in ("git clone --quiet --no-local --no-hardlinks --no-checkout",
                     'sudo mktemp -d /var/lib/lagrange-paper-fixture-source.XXXXXXXX',
                     'status --porcelain --untracked-files=all', "chown -R 0:0 --"):
            self.assertIn(line, fast_run)
            self.assertIn(line, trees)
        self.assertTrue(trees.endswith('prepare_tree "$IMAGE_COMMIT" R5_PAPER_SOURCE_ROOT\n'
                                       'prepare_tree "$GITHUB_SHA" R5_PAPER_CODE_ROOT\n'))
        self.assertNotIn("rm -rf", "\n".join(row.get("run", "") for row in job["steps"]))
        self.assertNotIn("|| true", "\n".join(row.get("run", "") for row in job["steps"]))
        for row in job["steps"]:
            if "run" in row:
                parsed = subprocess.run(["bash", "-n"], input=row["run"], text=True,
                                        capture_output=True, timeout=5)
                self.assertEqual(parsed.returncode, 0, parsed.stderr)

    def test_upload_policy_admits_only_the_exact_dev_artifact(self) -> None:
        assert_artifact_upload_policy(DEV_WORKFLOW, self.workflow)
        def mutated(change):
            workflow = copy.deepcopy(self.workflow)
            change(workflow)
            return workflow
        def upload(workflow):
            return next(row for row in workflow["jobs"]["build-images"]["steps"]
                        if row.get("id") == "paper-dev-upload")
        def reorder(workflow):
            steps = workflow["jobs"]["build-images"]["steps"]
            steps.append(steps.pop(steps.index(upload(workflow))))
        mutations = {
            "retention": lambda w: upload(w)["with"].update({"retention-days": "7"}),
            "path": lambda w: upload(w)["with"].update({"path": "${{ runner.temp }}/**"}),
            "name": lambda w: upload(w)["with"].update({"name": "paper-lifecycle-dev-images"}),
            "missing files": lambda w: upload(w)["with"].update({"if-no-files-found": "warn"}),
            "action": lambda w: upload(w).update({"uses": "actions/upload-artifact@v4"}),
            "second upload": lambda w: w["jobs"]["run-fixture"]["steps"].append(
                {"uses": R4_UPLOAD_ACTION, "with": {"path": "output"}}),
            "after fixture": reorder,
            "download action": lambda w: w["jobs"]["run-fixture"]["steps"].append(
                {"uses": "actions/download-artifact@0000000000000000000000000000000000000000"}),
        }
        for name, change in mutations.items():
            with self.subTest(mutation=name), self.assertRaises(AssertionError):
                assert_artifact_upload_policy(DEV_WORKFLOW, mutated(change))
        # The exception belongs to this workflow name only.
        _, smoke = load_workflow("research-smoke.yml")
        smoke = copy.deepcopy(smoke)
        smoke["jobs"]["research-smoke"]["steps"].append(copy.deepcopy(DEV_UPLOAD_STEP))
        with self.assertRaisesRegex(AssertionError, "not approved in this workflow"):
            assert_artifact_upload_policy("research-smoke.yml", smoke)
        ci = copy.deepcopy(self.ci)
        ci["jobs"]["paper-lifecycle-fast"]["steps"].append(copy.deepcopy(DEV_UPLOAD_STEP))
        with self.assertRaisesRegex(AssertionError, "only the two exact optional R4"):
            assert_artifact_upload_policy("ci.yml", ci)
        # The actions: read exception is bound to this workflow's run-fixture job only.
        with self.assertRaisesRegex(AssertionError, "job permissions expanded"):
            assert_cache_policy(self.workflow)
        widened = mutated(lambda w: w["jobs"]["build-images"].update(
            {"permissions": {"contents": "read", "actions": "read"}}))
        with self.assertRaisesRegex(AssertionError, "job permissions expanded"):
            assert_cache_policy(widened, DEV_WORKFLOW)
        widened = mutated(lambda w: w["jobs"]["run-fixture"]["permissions"].update({"actions": "write"}))
        with self.assertRaisesRegex(AssertionError, "job permissions expanded"):
            assert_cache_policy(widened, DEV_WORKFLOW)

    def run_step(self, step_id: str, env: dict, stubs: dict[str, str]) -> subprocess.CompletedProcess:
        script = self.step("run-fixture", step_id)["run"]
        directory = Path(env["RUNNER_TEMP"]) / "stub-bin"
        directory.mkdir(exist_ok=True)
        for name, body in stubs.items():
            path = directory / name
            path.write_text("#!/bin/bash\n" + body, encoding="utf-8")
            path.chmod(0o755)
        return subprocess.run(["bash", "--noprofile", "--norc", "-e", "-c", script],
                              env={"PATH": f"{directory}:/usr/bin:/bin", **env},
                              capture_output=True, text=True, timeout=20)

    GIT_STUB = r"""printf '%s\n' "$*" >>"$STUB_LOG"
case "$*" in
  "rev-parse HEAD") printf '%s\n' "$STUB_HEAD" ;;
  "merge-base --is-ancestor $IMAGE_COMMIT $GITHUB_SHA") exit "$STUB_ANCESTOR" ;;
  "-c core.quotePath=false diff --no-renames --name-only -z $IMAGE_COMMIT $GITHUB_SHA --") cat -- "$STUB_PATHS" ;;
  *) exit 97 ;;
esac
"""

    def test_path_guard_is_deny_by_default_and_splits_renames(self) -> None:
        image, head = "a" * 40, "b" * 40
        allowed = ["scripts/ops/owner-beta-paper-genuine-fixture.py",
                   "scripts/ops/lib/owner-beta-paper-operations.py", "scripts/ci/test_ci_contract.py",
                   "scripts/qa/dev-check.py", "docs/ROADMAP.md", "docs/contracts/other.json",
                   ".github/workflows/paper-lifecycle-dev.yml", "README.md", "AGENTS.md"]
        refused = ["crates/api-server/src/main.rs",
                   "docs/contracts/owner-beta-paper-audit-projection-v1.json",
                   "scripts/ops/lib/release-build-layout.sh", "scripts/ops/lib/release-image-manifest.sh",
                   "scripts/ops/lib/build-resource-policy.py", "scripts/ops/build-paper-fixture-images.sh",
                   "scripts/ops/build-production-images.sh", "deploy/compose/compose.yml",
                   "deploy/build/release-build-layout.json", "migrations/0070_new.up.sql", "Cargo.lock",
                   "crates/job-queue/README.md", "scripts/other.py", "scripts/opsx/a.py", ".dockerignore",
                   "Dockerfile", "tests/integration/migration-contract/tests/paper_0067.rs",
                   "scripts/ops\nline.py"]
        with tempfile.TemporaryDirectory(prefix="dev path guard ") as temp:
            log, paths = Path(temp) / "git.log", Path(temp) / "paths"
            def guard(changed, *, commit=image, current=head, ancestor=0):
                log.write_text("")
                paths.write_bytes(b"".join(item.encode() + b"\0" for item in changed))
                return self.run_step("dev-path-guard", {
                    "IMAGE_COMMIT": commit, "GITHUB_SHA": head, "RUNNER_TEMP": temp,
                    "STUB_LOG": str(log), "STUB_HEAD": current, "STUB_ANCESTOR": str(ancestor),
                    "STUB_PATHS": str(paths)}, {"git": self.GIT_STUB})
            for changed in ([], allowed):
                result = guard(changed)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f"PAPER_DEV_PATH_GUARD=ALLOWED changed_paths={len(changed)}", result.stdout)
                self.assertIn(f"-c core.quotePath=false diff --no-renames --name-only -z {image} {head} --",
                              log.read_text())
            for path in refused:
                with self.subTest(path=path):
                    result = guard([*allowed, path])
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertIn("PAPER_DEV_PATH_GUARD=REFUSED", result.stderr)
                    quoted = subprocess.run(["bash", "-c", 'printf "%q" "$1"', "-", path],
                                            capture_output=True, text=True).stdout
                    self.assertIn("  " + quoted + "\n", result.stderr)
                    for item in allowed:
                        self.assertNotIn("  " + item + "\n", result.stderr)
            for commit in ("", "A" * 40, "a" * 39, "a" * 41, "g" * 40, "$(touch x)" + "a" * 30, "a" * 40 + "\n"):
                with self.subTest(commit=commit):
                    result = guard(allowed, commit=commit)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(log.read_text(), "")
            for kwargs in ({"ancestor": 1}, {"current": "c" * 40}):
                with self.subTest(**kwargs):
                    result = guard(allowed, **kwargs)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertNotIn("diff", log.read_text())

    GH_STUB = r"""printf '%s\n' "$*" >>"$STUB_LOG"
case "$*" in
  "api -X GET repos/$GITHUB_REPOSITORY/actions/artifacts -f name=paper-lifecycle-dev-images-$IMAGE_COMMIT -f per_page=100")
    cat -- "$STUB_LISTING" ;;
  "api repos/$GITHUB_REPOSITORY/actions/runs/"*) cat -- "$STUB_RUN" ;;
  "run download "*" -R $GITHUB_REPOSITORY -n paper-lifecycle-dev-images-$IMAGE_COMMIT -D "*)
    for file in $STUB_FILES; do printf 'x' >"${@: -1}/$file"; done ;;
  *) exit 97 ;;
esac
"""

    @unittest.skipUnless(shutil.which("jq"), "jq is required for the artifact lookup")
    def test_artifact_lookup_selects_only_this_workflows_newest_unexpired_dispatch(self) -> None:
        image, repo = "a" * 40, "owner/repo"
        name = "paper-lifecycle-dev-images-" + image
        def artifact(run_id, created, *, expired=False, sha=image, fork=False, artifact_name=name):
            return {"name": artifact_name, "expired": expired, "created_at": created,
                    "workflow_run": {"id": run_id, "head_sha": sha, "repository_id": 7,
                                     "head_repository_id": 8 if fork else 7}}
        listing = {"artifacts": [
            artifact(1, "2026-11-01T00:00:00Z"), artifact(2, "2026-11-02T00:00:00Z"),
            artifact(3, "2026-11-03T00:00:00Z", expired=True), artifact(4, "2026-11-04T00:00:00Z", fork=True),
            artifact(5, "2026-11-05T00:00:00Z", sha="b" * 40),
            artifact(6, "2026-11-06T00:00:00Z", artifact_name=name + "-other")]}
        run = {"event": "workflow_dispatch", "head_sha": image, "path": ".github/workflows/" + DEV_WORKFLOW,
               "repository": {"full_name": repo}, "head_repository": {"full_name": repo}}
        with tempfile.TemporaryDirectory(prefix="dev artifact lookup ") as temp:
            log, env_file = Path(temp) / "gh.log", Path(temp) / "github-env"
            listing_path, run_path = Path(temp) / "listing.json", Path(temp) / "run.json"
            def lookup(listing_value, run_value, files="images.tar.zst release-manifest checks.json"):
                log.write_text("")
                env_file.write_text("")
                listing_path.write_text(json.dumps(listing_value))
                run_path.write_text(json.dumps(run_value))
                return self.run_step("dev-images-download", {
                    "IMAGE_COMMIT": image, "GITHUB_REPOSITORY": repo, "GH_TOKEN": "unused",
                    "RUNNER_TEMP": temp, "GITHUB_ENV": str(env_file), "STUB_LOG": str(log),
                    "STUB_LISTING": str(listing_path), "STUB_RUN": str(run_path), "STUB_FILES": files},
                    {"gh": self.GH_STUB})
            result = lookup(listing, run)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("PAPER_DEV_IMAGES_RUN=2\n", result.stdout)
            calls = log.read_text().splitlines()
            self.assertEqual(calls[1], f"api repos/{repo}/actions/runs/2")
            self.assertTrue(calls[2].startswith(f"run download 2 -R {repo} -n {name} -D {temp}/"))
            directory = env_file.read_text().strip().split("=", 1)[1]
            self.assertEqual(sorted(path.name for path in Path(directory).iterdir()),
                             ["checks.json", "images.tar.zst", "release-manifest"])
            self.assertEqual(lookup(listing, dict(run, path=run["path"] + "@refs/heads/main")).returncode, 0)
            refusals = {
                "no artifact": ({"artifacts": [artifact(3, "2026-11-03T00:00:00Z", expired=True)]}, run),
                "pull request run": (listing, dict(run, event="pull_request")),
                "other workflow": (listing, dict(run, path=".github/workflows/ci.yml")),
                "other commit": (listing, dict(run, head_sha="b" * 40)),
                "fork head": (listing, dict(run, head_repository={"full_name": "fork/repo"})),
            }
            for case, (listing_value, run_value) in refusals.items():
                with self.subTest(case=case):
                    result = lookup(listing_value, run_value)
                    self.assertEqual(result.returncode, 1, result.stderr)
                    self.assertNotIn("run download", log.read_text())
                    self.assertEqual(env_file.read_text(), "")
            result = lookup(listing, run, files="images.tar.zst release-manifest")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(env_file.read_text(), "")

    def test_loaded_images_must_match_the_stored_manifest_and_checks(self) -> None:
        run = self.step("run-fixture", "dev-images-load")["run"]
        source = run.split("<<'PAPER_DEV_IMAGES'\n", 1)[1].split("\nPAPER_DEV_IMAGES", 1)[0]
        commit, placeholder = "a" * 40, "sha256:" + "a" * 64
        loaded = {"api-server": "sha256:" + "1" * 64, "paper-scheduler": "sha256:" + "2" * 64}
        def rows(ids, row_commit=commit):
            return ["LAGRANGE_RELEASE_MANIFEST_V3", "commit|" + row_commit] + [
                f"image|{service}|lagrange-station-{service}:{row_commit}|{ids[service]}|{row_commit}"
                for service in self.SERVICES]
        ids = {service: loaded.get(service, placeholder) for service in self.SERVICES}
        checks = {"mode": "lifecycle-subset", "source_commit": commit,
                  "services": [{"service": s, "image_id": ids[s], "revision": commit, "image_ref": "x"}
                               for s in self.SERVICES]}
        def check(manifest_bytes, checks_value, observed=loaded):
            with tempfile.TemporaryDirectory(prefix="dev images ") as temp:
                manifest, checks_path = Path(temp) / "release-manifest", Path(temp) / "checks.json"
                manifest.write_bytes(manifest_bytes)
                checks_path.write_text(json.dumps(checks_value))
                return subprocess.run([sys.executable, "-", str(manifest), str(checks_path), commit,
                                       *(f"{key}={value}" for key, value in observed.items())],
                                      input=source, text=True, capture_output=True, timeout=5)
        valid = ("\n".join(rows(ids)) + "\n").encode()
        result = check(valid, checks)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "PAPER_DEV_IMAGES=BOUND_TO_IMAGE_COMMIT\n")
        refusals = {
            "other commit": (("\n".join(rows(ids, "b" * 40)) + "\n").encode(), checks, loaded),
            "built id differs": (valid, checks, dict(loaded, **{"api-server": "sha256:" + "3" * 64})),
            "skipped id is real": (("\n".join(rows(dict(ids, web="sha256:" + "4" * 64))) + "\n").encode(),
                                   checks, loaded),
            "loaded placeholder": (("\n".join(rows(dict(ids, **{"paper-scheduler": placeholder}))) + "\n").encode(),
                                   checks, dict(loaded, **{"paper-scheduler": placeholder})),
            "extra row": (valid + b"image|extra|x|" + placeholder.encode() + b"|" + commit.encode() + b"\n",
                          checks, loaded),
            "crlf": (valid.replace(b"\n", b"\r\n"), checks, loaded),
            "missing final newline": (valid[:-1], checks, loaded),
            "full mode checks": (valid, dict(checks, mode="full"), loaded),
            "checks image differs": (valid, dict(checks, services=checks["services"][::-1]), loaded),
            "loaded set": (valid, checks, dict(loaded, web="sha256:" + "5" * 64)),
        }
        for case, (manifest_bytes, checks_value, observed) in refusals.items():
            with self.subTest(case=case):
                result = check(manifest_bytes, checks_value, observed)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("BOUND_TO_IMAGE_COMMIT", result.stdout)


class PaperSqlEvidencePrintingTests(unittest.TestCase):
    def print_witness(self, witness: dict) -> str:
        _, workflow = load_workflow("ci.yml")
        script = next(step["run"] for step in
                      workflow["jobs"]["postgres-integration-validation"]["steps"]
                      if step.get("name") == "Print sanitized R5 Paper SQL evidence")
        source = script.split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
        with tempfile.TemporaryDirectory(prefix="paper SQL print ") as root:
            evidence = Path(root) / "result.json"
            summary = Path(root) / "summary.md"
            evidence.write_text(json.dumps({"status": "FAIL", "test_results": [{
                "name": "paper_0067::audit::audit_read_only_multi_owner_exact_rows_and_actor_restore",
                "result": "FAIL", "exit_code": 101, "failure_witness": witness,
            }]}))
            result = subprocess.run(
                [sys.executable, "-", str(evidence), str(summary)],
                input=source, text=True, capture_output=True, check=True,
            )
            self.assertEqual(result.stderr, "")
            self.assertEqual(summary.read_text(), result.stdout)
            return result.stdout

    def test_all_producer_stages_and_numeric_cursors_survive_ci_printing(self) -> None:
        producer = runpy.run_path(str(
            ROOT / "deploy/db/integration-validation/r5-paper-sql.py"
        ))
        stages = sorted(producer["TEST_WITNESS_STAGES"])
        for offset in range(0, len(stages), 16):
            with self.subTest(offset=offset):
                records = [{"stage": stage, "outcome": "DATABASE_ERROR", "sqlstate": "42725",
                            "sql_position": index + 1,
                            "sql_position_kind": "ORIGINAL" if index % 2 else "INTERNAL"}
                           for index, stage in enumerate(stages[offset:offset + 16])]
                raw = b"\n".join(producer["TEST_WITNESS_MARKER"] + json.dumps(item).encode()
                                 for item in records)
                witness = producer["parse_failure_witness"](raw)
                self.assertIsNotNone(witness)
                output = self.print_witness(witness)
                row = next(line for line in output.splitlines()
                           if line.startswith("| `paper_0067::") and '"test_witnesses"' in line)
                printed = json.loads(row.split("`")[3])
                self.assertEqual(printed, witness)
                self.assertEqual(printed["test_witnesses"], records)

    def test_source_owned_guards_match_all_three_protocol_gates_and_sql(self) -> None:
        producer = runpy.run_path(str(ROOT / "deploy/db/integration-validation/r5-paper-sql.py"))
        names = producer["TEST_WITNESS_GUARD_IDS"]
        rust = (ROOT / "tests/integration/migration-contract/tests/paper_0067.rs").read_text()
        constants = rust.split("const R5_PAPER_SQL_GUARDS: &[&str] = &[", 1)[1].split("];", 1)[0]
        self.assertEqual(set(re.findall(r'"([a-z0-9_]+)"', constants)), names)
        sql = "\n".join((ROOT / path).read_text() for path in (
            "deploy/db/owner-beta-paper-audit.sql",
            "migrations/0068_owner_beta_paper_operations_v1.up.sql"))
        self.assertEqual(set(re.findall(r"CONSTRAINT='([a-z0-9_]+)'", sql)), names)
        for guard in sorted(names):
            item = {"stage": "AUDIT_READ", "outcome": "DATABASE_ERROR", "sqlstate": "23514",
                    "guard_id": guard}
            raw = producer["TEST_WITNESS_MARKER"] + json.dumps(item).encode()
            witness = producer["parse_failure_witness"](raw)
            output = self.print_witness(witness)
            row = next(line for line in output.splitlines()
                       if line.startswith("| `paper_0067::") and '"test_witnesses"' in line)
            self.assertEqual(json.loads(row.split("`")[3])["test_witnesses"], [item])
        for guard in ("paper_audit_SECRET_SENTINEL", "SECRET_SENTINEL", "", None, True, 42,
                      "paper_audit_valuation_rows\nSECRET_SENTINEL", "paper_audit_valuation_rowѕ"):
            item["guard_id"] = guard
            output = self.print_witness({"categories": [], "panic_locations": [], "sqlstates": [],
                                         "truncated": False, "test_witnesses": [item]})
            self.assertNotIn("Sanitized failure witness", output)
            self.assertNotIn("SECRET_SENTINEL", output)

    def test_recovery_fixture_transport_witnesses_survive_both_sanitizers(self) -> None:
        fixture = runpy.run_path(str(ROOT / "deploy/db/integration-validation/r5-paper-sql.py"))
        records = [
            {"stage": "RECOVERY_SETTLEMENT_SNAPSHOT", "outcome": "SQLX_IO_UNEXPECTED_EOF"},
            {"stage": "RECOVERY_SETTLEMENT_OBSERVATION", "outcome": "SQLX_IO_CONNECTION_RESET"},
            {"stage": "RECOVERY_SETTLEMENT_COMMIT", "outcome": "SQLX_IO_BROKEN_PIPE"},
            {"stage": "RECOVERY_SETTLEMENT_COMMIT", "outcome": "SQLX_IO_TIMED_OUT"},
            {"stage": "RECOVERY_SETTLEMENT_COMMIT", "outcome": "SQLX_IO_CONNECTION_ABORTED"},
            {"stage": "HISTORICAL_RECOVERY_READER", "outcome": "SQLX_IO_OTHER"},
            {"stage": "HISTORICAL_RECOVERY_READER", "outcome": "FIXTURE_IO"},
        ]
        marker = fixture["TEST_WITNESS_MARKER"]
        raw = b"\n".join(marker + json.dumps(record).encode() for record in records)
        witness = fixture["parse_failure_witness"](raw)
        self.assertIsNotNone(witness)
        self.assertEqual(witness["test_witnesses"], records)
        output = self.print_witness(witness)
        row = next(line for line in output.splitlines()
                   if line.startswith("| `paper_0067::") and '"test_witnesses"' in line)
        self.assertEqual(json.loads(row.split("`")[3])["test_witnesses"], records)

        for invalid in (
            dict(records[0], outcome="SQLX_IO_SECRET_SENTINEL"),
            dict(records[0], stage="RECOVERY_SECRET_SENTINEL"),
            dict(records[0], message="SECRET_SENTINEL"),
        ):
            with self.subTest(invalid=invalid):
                self.assertIsNone(fixture["parse_failure_witness"](
                    marker + json.dumps(invalid).encode()
                ))
                output = self.print_witness(dict(witness, test_witnesses=[invalid]))
                self.assertNotIn("Sanitized failure witness", output)
                self.assertNotIn("SECRET_SENTINEL", output)

    def test_ci_printing_rejects_invalid_cursor_pairs_and_free_form_fields(self) -> None:
        valid = {"stage": "AUDIT_READ", "outcome": "DATABASE_ERROR", "sqlstate": "42725",
                 "sql_position": 123, "sql_position_kind": "INTERNAL"}
        invalid = [dict(valid, sql_position=value)
                   for value in (True, 0, -1, 1000001, "123", 1.5)]
        invalid.extend([
            {key: value for key, value in valid.items() if key != "sql_position"},
            {key: value for key, value in valid.items() if key != "sql_position_kind"},
            dict(valid, sql_position_kind="SECRET_SENTINEL"),
            dict(valid, query="SECRET_SENTINEL"),
        ])
        for record in invalid:
            with self.subTest(record=record):
                output = self.print_witness({"categories": [], "panic_locations": [],
                                             "sqlstates": [], "truncated": False,
                                             "test_witnesses": [record]})
                self.assertNotIn("Sanitized failure witness", output)
                self.assertNotIn("SECRET_SENTINEL", output)


class ResearchSmokeCleanupTests(unittest.TestCase):
    def run_cleanup(
        self, original_exit: int = 0, failure: str = "", probe: bool = False
    ) -> subprocess.CompletedProcess[str]:
        source = (ROOT / "scripts/qa/research-worker-smoke.sh").read_text("utf-8")
        functions = source.split("cleanup_command() {", 1)[1].split(
            "trap cleanup EXIT", 1
        )[0]
        functions = "cleanup_command() {" + functions
        if probe:
            functions += "probe_cleanup() {" + source.split(
                "probe_cleanup() {", 1
            )[1].split("  trap probe_cleanup EXIT", 1)[0]
        stubs = r'''
rc() {
  printf '%s\n' 'PRIVATE_DIAGNOSTIC_SENTINEL' >&2
  if [ "$1" = "$FAILURE" ]; then return 17; fi
}
dkr() {
  printf '%s\n' 'PRIVATE_DIAGNOSTIC_SENTINEL' >&2
  if [ "$1 $2" = 'ps -aq' ]; then
    if [ "$FAILURE" = query ]; then return 19; fi
    if [ "$FAILURE" = remaining ]; then printf '%s\n' 'PRIVATE_RESOURCE_SENTINEL'; fi
  fi
  if [ "$1 $2" = 'volume rm' ] && [ "$FAILURE" = probe ]; then return 23; fi
  return 0
}
created=1
context_audit_created=1
smoke_started=0 build_seconds=0 host_cargo_seconds=0
research_worker_cache_promoted=false candidate_runner_cache_promoted=false
research_worker_cache_bytes=0 candidate_runner_cache_bytes=0
GITHUB_OUTPUT=/dev/null
project=isolated-cleanup-test
context_audit_tag=isolated-cleanup-test-context
raw_volume=a curated_volume=b outside_volume=c binary_volume=d cargo_home_volume=e cargo_target_volume=f
'''
        with tempfile.TemporaryDirectory() as directory:
            script = "set -euo pipefail\n" + functions + stubs
            script += f"trap {'probe_cleanup' if probe else 'cleanup'} EXIT\nexit {original_exit}\n"
            return subprocess.run(
                ["bash", "-c", script],
                env={"PATH": os.defpath, "FAILURE": failure, "temp_root": directory},
                text=True,
                capture_output=True,
                timeout=10,
                check=False,
            )

    def test_success_records_absence_and_every_cleanup_stage(self) -> None:
        result = self.run_cleanup()
        self.assertEqual(result.returncode, 0, result.stderr)
        for step in (
            "stop-research", "empty-fixture-data", "compose-down",
            "project-containers", "project-volumes", "project-networks",
            "context-image", "context-image-absence", "temporary-directory",
        ):
            self.assertIn(f"cleanup step={step} exit=0", result.stdout)
        self.assertIn("original_exit=0 cleanup_exit=0", result.stdout)
        self.assertNotIn("PRIVATE_", result.stdout + result.stderr)

    def test_cleanup_failure_fails_an_otherwise_successful_smoke(self) -> None:
        result = self.run_cleanup(failure="down")
        self.assertEqual(result.returncode, 1)
        self.assertIn("step=compose-down exit=17", result.stdout)
        self.assertIn("step=temporary-directory exit=0", result.stdout)

    def test_cleanup_failure_preserves_the_original_failure(self) -> None:
        result = self.run_cleanup(original_exit=7, failure="down")
        self.assertEqual(result.returncode, 7)
        self.assertIn("original_exit=7 cleanup_exit=1", result.stdout)

    def test_failed_absence_query_is_unknown_and_fails_closed(self) -> None:
        result = self.run_cleanup(failure="query")
        self.assertEqual(result.returncode, 1)
        self.assertIn("step=project-containers exit=19 remaining=UNKNOWN", result.stdout)
        self.assertNotIn("PRIVATE_", result.stdout + result.stderr)

    def test_leftover_resources_fail_without_printing_names(self) -> None:
        result = self.run_cleanup(failure="remaining")
        self.assertEqual(result.returncode, 1)
        self.assertIn("step=project-containers exit=0 remaining=PRESENT", result.stdout)
        self.assertNotIn("PRIVATE_", result.stdout + result.stderr)

    def test_probe_removal_failure_fails_an_otherwise_successful_probe(self) -> None:
        result = self.run_cleanup(failure="probe", probe=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("step=raw-probe-volumes exit=23", result.stdout)

    def test_probe_removal_failure_preserves_the_original_failure(self) -> None:
        result = self.run_cleanup(original_exit=7, failure="probe", probe=True)
        self.assertEqual(result.returncode, 7)
        self.assertIn("raw-probe cleanup original_exit=7 cleanup_exit=1", result.stdout)


if __name__ == "__main__":
    unittest.main()

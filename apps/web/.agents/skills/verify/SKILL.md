---
name: verify
description: Verify a Lagrange Station web UI change in Chromium. Use for member and Owner recommendations, VTS preview and balance fixtures, session recovery, backtests, stock signal beta, or Paper account browser journeys.
---

# Verify the Lagrange Station web UI

Choose the user action in the [feature map](features/README.md). Run commands in Bash from the repository root. Use the hosted `web` job for browser work on the shared production host. Use the interactive driver on a separate Linux development machine when a change needs screenshots or has yet to reach a remote ref.

## Launch

Use the `CI` run already testing the intended commit, or dispatch a fresh run. The hosted commands require Git, authenticated `gh`, `jq` and Python 3. Keep the variables in one Bash session. The example verifies `main`. For a published topic branch, set `ref` to that branch. Check `git status --short` first. A hosted runner can exercise only the source in its checkout.

```bash
cd "$(git rev-parse --show-toplevel)"
set -euo pipefail
repo=sihioov/Lagrange
sha=$(git rev-parse HEAD)
ref=main
git status --short
started=$(date -u +%FT%TZ)
test "$(gh api "repos/$repo/commits/$ref" --jq .sha)" = "$sha"
gh workflow run ci.yml --repo "$repo" --ref "$ref"
```

Record the run ID returned by GitHub. For a CLI that prints no ID, use this lookup once the dispatch appears. An empty or ambiguous result requires checking the run list before continuing.

```bash
run_id=$(gh run list --repo "$repo" --workflow ci.yml --event workflow_dispatch \
  --branch "$ref" --commit "$sha" --created ">=$started" --json databaseId |
  jq -er 'if length == 1 then .[0].databaseId else error("expected one new dispatch") end')
```

The Web job installs the locked npm dependencies and Playwright Chromium on a fresh VM. Its browser step runs `bash scripts/qa/candidate-web-e2e.sh`. The runner starts Next.js and its in-memory synthetic API on private loopback ports. Each spec seeds its session and scenario. This path uses a synthetic member or Owner and needs no database migration, provider key or Auth0 account.

## Doctor

Inspect the job in the selected run. Retry this read while the job is queued or running.

```bash
gh run view "$run_id" --repo "$repo" --json headSha,jobs |
  jq '{revision: .headSha, web: [.jobs[] | select(.name == "web") |
       {databaseId, status, conclusion, url}]}'
```

Inside the VM the runner checks the listener owner, synthetic API PID, lane and random run ID. The same identity must come back through the web relay and `/healthz` must return `ok`. The recommendation case then requires the signed-in strategy form before submitting anything. For a failed start, inspect the Web job's reported error and cleanup result.

## Drive

The hosted job drives the cases in one Chromium worker per lane. Follow the spec and test title in the [feature map](features/README.md#hosted-browser-cases) to identify the action. For the member recommendation case, Chromium fills **Lookback months** and **Top holdings**, saves the configuration, then opens **Recommendations** and clicks **Generate strategy proposal**. The case requires two polls of that run, first `PENDING`, then `SUCCEEDED`. It checks the new holdings and opens an earlier report from history. The interactive journey also reloads the page to check the submitted run reappears in history.

For a step-by-step drive with screenshots on a development machine, use the existing helper. From a fresh checkout, install Node 24 dependencies with `npm ci` at the root and install the matching browser with `npx playwright install chromium`. The helper checks the port ranges, memory and checkout before starting. Run one instance per checkout and one journey at a time.

```bash
driver=.claude/skills/verify-lagrange-web/scripts/verify-web
"$driver" up && (
  set -e
  trap '"$driver" down || exit 1' EXIT
  "$driver" doctor
  "$driver" drive recommendations.mjs
)
```

The interactive driver prints its run ID, URLs and evidence directory. The dashboard must render and `doctor` must verify the session, listener and run identity. Its production-host proof on 2026-12-01 had one-time Owner approval. Use the hosted route on that host.

## Evidence

After the Web job succeeds, save the selected case. Keep the shell variables from Launch. Substitute the mapped spec and literal test title when verifying another feature. For a pull request, GitHub may test a merge commit while `gh run view` reports the topic branch head. Use a worktree at the SHA printed by `git log -1 --format=%H` in the job’s checkout step when extracting its receipts.

```bash
web_job=$(gh run view "$run_id" --repo "$repo" --json jobs |
  jq -er '.jobs[] | select(.name == "web" and .conclusion == "success") | .databaseId')
mkdir -p target/verify-web
proof=$(mktemp -d "$PWD/target/verify-web/hosted-$web_job-XXXXXXXX")
apps/web/.agents/skills/verify/scripts/hosted-case "$web_job" recommendations.spec.ts \
  'member selects relative momentum, polls only its submitted run, and retains the prior report' \
  > "$proof/case.json"
jq -e '.cleanup_ok and .reservation_ok' "$proof/case.json"
```

Report the job URL, pinned spec, case title, observed result and proof path. If a case fails, retain the job link and record the first failed action or unmet fixture precondition. GitHub retains the case result and cleanup flags. The detailed network journal, ARIA snapshots and PNGs are available with the interactive driver. Capture before and after the action there. For a mutation, check its synthetic request and a second UI read. Use fixture controls only for preconditions or readback. Record each missed entry point. Scope the result to the web UI and the synthetic API contract.

## Cleanup

The hosted runner reaps its own processes and checks it can reserve the ports again before emitting the lane result. Verify that the receipt survived teardown with `test -s "$proof/case.json"`. For the interactive run, the exit trap calls `down` after success or failure. If startup was interrupted, check `"$driver" status` and run `"$driver" down` for the instance you started. Leave an existing instance with its owner. After teardown, check the printed evidence directory for `journeys/*/summary.json`, screenshots and ARIA snapshots.

## Helpers

Use `scripts/hosted-case --help` from this skill's directory for the receipt arguments. It reads a completed Web job with `gh api`, checks its logged checkout against local HEAD and resolves the test title in the committed spec. It emits JSON for a single passing Chromium attempt after cleanup. The [interactive driver and recipes](../../../../../.claude/skills/verify-lagrange-web/SKILL.md) cover direct browser control and screenshots.

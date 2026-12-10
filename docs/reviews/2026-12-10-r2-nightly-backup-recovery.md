# R2-09 nightly backup recovery on 2026-12-10

[R2-09 and R5-04](../ROADMAP.md) remain open. [Issue #104](https://github.com/sihioov/Lagrange/issues/104) tracks the backup part of ETF11 first acceptance.

## Production readback

The read-only checks at 13:48–13:52 KST found:

| Check | Result |
| --- | --- |
| Current release | `6ecd3ff619e7432a3d6c429845ea1e910c94745c` |
| Loaded nightly override | `50-nightly-simulation.conf` still selects `52afdd84281de2adf724ed943cb91e26e9547287` for the entrypoint and rollout credential. It grants write access to `/srv/backups/lagrange-r4-validation/daily-simulation` and `/var/lib/lagrange/backup-state`. Systemd reports no pending reload. |
| Scheduling | The daily and weekly backup timers are disabled and inactive. The nightly service is inactive. The legacy weekly verifier last failed on 11/29 with exit 1. The status observer timer is active. |
| Cohort | The API, Beta runner, Daily producer, Daily admitter, simulation runner, V2 runner, and PostgreSQL are running, healthy, and have zero restarts. The six application containers carry `6ecd3ff6`. The simulation runner's restart policy is `no`. The other six use `unless-stopped`. |
| Free bytes | The visible backup parent and scheduler state parent are on `/`, with 42,991,919,104 bytes available. Docker is on `/data`, with 445,822,668,800 bytes available in the same sample. Check the protected child mount and state workspace before using these numbers. |
| Retention authority | The 40 GiB grant expired after 12/04. The last documented combined inventory was 10 sets and 25.82 GiB on 12/06. It already exceeded the old 20 GiB cap. The [12/07 backup and restore](2026-12-04-daily-replay-cpu.md#12월-7일-운영-전환과-재시작) used application `bd187025` before the switch. Its location and size were outside this readback. |
| Protected evidence pending | The account used for this survey lacks access to the canonical nightly configuration, maintenance manifest, scheduler history, and encrypted archive root. The current retained bytes and counts, exact protected cap and free-space floor, latest set and size, compatible maintenance tuple, and live DB control and date pins require an authorized read. |

The installed scheduler checks its own revision and the `current` link before it calls the sequencer. The stale override fails that check. Rebinding the override alone would leave the capacity decision open. [Scheduler checks](../../scripts/ops/nightly-simulation-backup.py#L182) · [Capacity checks](../../scripts/ops/lib/owner-beta-daily-backup.py#L1452)

## Owner read-only inventory

Open a root shell on the production host (`sudo -i` for an authorized operator). Run `id -u` in that same shell and confirm it prints `0`. With both backup timers inactive and the backup service idle, paste the entire block, including the final `PY` line. The command loads only the immutable installed release named below; do not run checkout code as root. It reads the protected configuration, completion markers, file sizes, and scheduler records. It prints selected fields and aggregate sizes only after every check passes. It never reads ciphertext contents or opens the backup key. A failed step prints its fixed name.

```bash
/usr/bin/python3 -I -S -B - <<'PY'
import json
import os
from pathlib import Path
import runpy
import stat
from types import SimpleNamespace

app = "6ecd3ff619e7432a3d6c429845ea1e910c94745c"
install_root = Path("/opt/lagrange")
release = install_root / "releases" / app
phase = "installed-release"
try:
    if os.readlink(install_root / "current") != f"releases/{app}":
        raise ValueError
    installer = runpy.run_path(str(release / "scripts/ops/install-nightly-simulation-backup.py"))
    nightly = installer["nightly"]
    daily = installer["load"]("owner-beta-daily-backup")
    paper = daily._paper_backup_module()
    layout = nightly.Layout()

    phase = "locks"
    with installer["scheduler_lock"]() as state_fd, installer["release_lock"]():
        phase = "protected-pins"
        if os.readlink(install_root / "current") != f"releases/{app}":
            raise ValueError
        old_release, expected_bindings = installer["deployment"](retiring=True)
        binding_path = installer["SYSTEMD"] / "lagrange-production-backup.service.d" / installer["DROP_IN"]
        binding = installer["read"](binding_path, 0o644)
        if binding not in expected_bindings:
            raise ValueError

        config = nightly.read_config(layout)
        raw = installer["read"](config["config_file"], 0o600, nightly.MAINTENANCE_BYTES)
        if nightly.digest(raw) != config["config_sha256"]:
            raise ValueError
        values = installer["config_values"](raw)
        root = installer["unit_path"](values["BACKUP_ROOT"])
        if root != Path("/srv/backups/lagrange-r4-validation/daily-simulation"):
            raise ValueError
        if (values["LAGRANGE_CODE_COMMIT"] != config["application_commit"]
                or values["DAILY_BACKUP_TOOL_COMMIT"] != config["tool_commit"]):
            raise ValueError
        manifest = values["DAILY_BACKUP_TOOL_MANIFEST"]
        if not nightly.install.is_hash(manifest):
            raise ValueError
        installer["package"].read_manifest(
            install_root / "maintenance" / config["tool_commit"], config["application_commit"],
            install_root=install_root, expected_hash=manifest)
        current, _ = daily.install.verify_config(str(release), app)

        phase = "archive-inventory"
        with nightly.install.root_directory(str(root)) as root_fd:
            nightly.install.directory_info(root_fd, 0, 0, 0o700)
            sets = daily.Storage.sets(SimpleNamespace(root=str(root), set_size=daily.Storage.set_size))
            paper_bytes = paper._PaperStorage.retained_paper_capacity(
                SimpleNamespace(root=str(root), prefix="backup-paper-", daily=daily))
            names = daily.bounded_names(root_fd, 10000)
            paper_names = {name for name in names if paper._PAPER_SET.fullmatch(name)}
            daily_by_name = {row["name"]: row for row in sets}
            combined = [row for row in sets if row.get("nightly_combined")]
            combined_sizes = [row["size"] for row in combined]
            try:
                latest_info = os.stat("latest", dir_fd=root_fd, follow_symlinks=False)
                if not stat.S_ISLNK(latest_info.st_mode) or latest_info.st_uid != 0:
                    raise ValueError
                latest = os.readlink("latest", dir_fd=root_fd)
            except FileNotFoundError:
                latest = None
            if latest is None and (daily_by_name or paper_names):
                raise ValueError
            if latest is not None and latest not in daily_by_name and latest not in paper_names:
                raise ValueError

            latest_members = None
            if latest in daily_by_name:
                latest_members = daily_by_name[latest]["members"]
                latest_format = "daily-legacy-raw-curated" if "raw.tar.enc" in latest_members else "daily-bundle"
            elif latest in paper_names:
                latest_members = {*paper._PAPER_MEMBERS, "metadata.json", "COMPLETE"}
                latest_format = "paper-bundle"
            else:
                latest_format = None

            latest_bytes = bundle_bytes = pg_dump_bytes = raw_bytes = curated_bytes = None
            if latest is not None:
                with nightly.install.child_directory(root_fd, latest, 0, 0, 0o700) as set_fd:
                    latest_bytes = daily.Storage.set_size(set_fd, latest_members)
                    bundle_bytes = (daily.Storage.set_size(set_fd, ["files.bundle.enc"])
                                    if "files.bundle.enc" in latest_members else None)
                    pg_dump_bytes = (daily.Storage.set_size(set_fd, ["postgres.dump.enc"])
                                     if "postgres.dump.enc" in latest_members else None)
                    raw_bytes = (daily.Storage.set_size(set_fd, ["raw.tar.enc"])
                                 if "raw.tar.enc" in latest_members else None)
                    curated_bytes = (daily.Storage.set_size(set_fd, ["curated.tar.enc"])
                                     if "curated.tar.enc" in latest_members else None)
            archive = os.fstatvfs(root_fd)
            state = os.fstatvfs(state_fd)
            inventory = {
                "combined_count": len(combined_sizes), "combined_bytes": sum(combined_sizes),
                "largest_combined_bytes": max(combined_sizes, default=0),
                "paper_count": len(paper_names), "paper_bytes": paper_bytes,
                "other_count": len(sets) - len(combined_sizes),
                "other_bytes": sum(row["size"] for row in sets) - sum(combined_sizes),
                "latest": latest, "latest_format": latest_format, "latest_bytes": latest_bytes,
                "latest_bundle_cipher_bytes": bundle_bytes,
                "latest_pg_dump_cipher_bytes": pg_dump_bytes,
                "latest_raw_cipher_bytes": raw_bytes,
                "latest_curated_cipher_bytes": curated_bytes,
                "backup_free_bytes": archive.f_bavail * archive.f_frsize,
                "state_free_bytes": state.f_bavail * state.f_frsize,
                "same_filesystem": os.fstat(root_fd).st_dev == os.fstat(state_fd).st_dev,
            }

        phase = "scheduler-history"
        today_claimed = nightly.check_history(state_fd)

        phase = "protected-pins-recheck"
        if os.readlink(install_root / "current") != f"releases/{app}":
            raise ValueError
        final_old_release, final_bindings = installer["deployment"](retiring=True)
        if (final_old_release != old_release or final_bindings != expected_bindings
                or installer["read"](binding_path, 0o644) != binding
                or nightly.read_config(layout) != config
                or installer["read"](config["config_file"], 0o600, nightly.MAINTENANCE_BYTES) != raw
                or daily.install.verify_config(str(release), app)[0] != current):
            raise ValueError
        installer["package"].read_manifest(
            install_root / "maintenance" / config["tool_commit"], config["application_commit"],
            install_root=install_root, expected_hash=manifest)

        print(json.dumps({"nightly": config, "backup_root": str(root), "tool_manifest": manifest,
                          **{key: int(values[key]) for key in (
                              "MAX_TOTAL_BYTES", "MIN_FREE_BYTES", "RETENTION_DAYS", "MIN_KEEP")}},
                         sort_keys=True))
        print(json.dumps(inventory, sort_keys=True))
        print("today_claimed=" + str(today_claimed).lower())
        print("current_config_first_session=" + current["first_auto_session"])
except Exception:
    raise SystemExit("inventory_failed=" + phase) from None
PY
```

Use the backup root's actual filesystem for space checks. The cap counts the recognized completed sets by logical bytes, including metadata and completion markers. The inventory does not establish integrity or restore success.

## Size one staffed run

If the Owner authorizes a run, record the exact cap in bytes, the free-space floor, one KST date and approved start window, and the time allowed for restore and operator recovery. Keep both timers disabled. A one-date grant limits downtime and accumulation. A recurring grant needs a retention policy and a separate authorization to enable the timer. Leaving both disabled preserves the archive while its recovery point continues to age.

- Use the applicable retained-byte total and the latest comparable set's measured size as a baseline for the next complete set. Estimate growth since that set before choosing the cap. The required cap is retained bytes plus the estimated complete new set, including its marker and metadata. The combined legacy-empty route requires its own root. The configured-OFF route counts Paper, Daily, Simulation and legacy sets in its selected root.
- Budget temporary space separately. The legacy-empty capture can hold the source plaintext, encrypted set, decrypted verification copy, extracted file tree, and isolated PostgreSQL data at once. Use three times the estimated complete-set size plus the unpacked file size and restored database footprint as a planning estimate. Allow for filesystem blocks, PostgreSQL WAL, and source growth. The bundle stores the same approved input under two aliases. Count both. The second restore has a smaller peak because the first capture's plaintext has been cleaned up.
- The configured-OFF path also writes a separate encrypted publication copy. Budget the source plaintext and cipher, decrypted restore copy, extracted files, and clone data in the scheduler date workspace. Budget the publication copy in the archive root. Add the two budgets when those paths share a filesystem. Use the configured-OFF archive's own audit, dataset, and database footprint. A legacy-empty set cannot establish that footprint.
- Require available bytes to cover peak consumption plus the protected `MIN_FREE_BYTES` floor. The stock preflight checks existing usage, room for a completion marker, and the floor. It does not reserve the estimated peak. An estimate based on the 12/06 aggregate alone cannot justify a new cap.

## Rebind, verify, and recover

The following steps require Owner authorization for their production effects. Reuse the installed [nightly installer](../../scripts/ops/install-nightly-simulation-backup.py#L273) and [Daily-ON procedure](../runbooks/production-release-and-backup.md#nightly-backup-after-daily-first-session-rebind).

1. Keep both timers disabled. Require settled history, no active backup or queued backup job, and the approved byte and time limits. When an unresolved attempt has a progress record whose config or sequencer hash differs from the current scheduler, `--acknowledge` refuses it with `NIGHTLY_RECOVERY_PINS`. Other history shapes use their own recovery checks; preserve every unresolved record and its original pins, then escalate rather than treating acknowledgement as a cross-release reset.
2. While the old canonical JSON still matches the loaded override, run the **current** immutable installer with `--retire`. It validates the original unit against the old release and preserves its bytes. Preserve the old canonical JSON with its file mode and hash. If retirement returns `RETIRED_CHECK_REQUIRED`, the drop-in rename is already durable; keep it and both timers off, then repeat this same installed `--retire` with the same pins before changing any config. Stop if the repeated retirement or its check refuses. Stage a new protected maintenance file bound to the current release and the compatible installed tool manifest. Use a separately named file so the old configuration hash remains valid. Set the current release's verified DB and installed first-session dates and the approved limits. Prepare the v2 nightly JSON and protected rollout credential for that same revision.
3. Install the staged JSON at the canonical path. Run the following preflight and bind the unit while the timers are disabled. The scheduler preflight is available outside the overnight window and records no dated attempt. The installer runs it again before publishing the unit. A refusal keeps scheduling off. Preserve the reported code. The installer can return `COMMAND` and the scheduler can return `NIGHTLY_CHILD_PREFLIGHT`. Use the direct preflight below to narrow the cause before retrying.

   ```bash
   app=6ecd3ff619e7432a3d6c429845ea1e910c94745c
   release="/opt/lagrange/releases/$app"
   config=/etc/lagrange/nightly-simulation-backup.json
   credential_dir="/etc/lagrange/release-manifests/nightly-simulation/$app"
   installer="$release/scripts/ops/install-nightly-simulation-backup.py"
   scheduler="$release/scripts/ops/nightly-simulation-backup.py"

   # Run the retirement from step 2 before replacing the canonical config.
   # /usr/bin/python3 -I -S -B "$installer" --retire

   set -eu

   if CREDENTIALS_DIRECTORY="$credential_dir" /usr/bin/python3 -I -S -B "$scheduler" \
     --config-file "$config" --preflight; then
     :
   else
     printf '%s\n' 'STOP: scheduler preflight refused; keep both timers disabled.' >&2
     exit 1
   fi

   if apply_result=$(/usr/bin/python3 -I -S -B "$installer" --apply 2>&1); then
     printf '%s\n' "$apply_result"
   else
     printf '%s\n' "$apply_result" >&2
     if [ "$apply_result" = 'NIGHTLY_BACKUP_INSTALL: FAILED PUBLISHED_CHECK_REQUIRED' ]; then
       # The new drop-in is already published. Keep its exact bytes and JSON.
       /usr/bin/python3 -I -S -B "$installer" --check || {
         printf '%s\n' 'STOP: published binding check refused; preserve bytes and keep timers disabled.' >&2
         exit 1
       }
       printf '%s\n' 'STOP: published binding checked; preserve it and resume only after review.' >&2
     else
       printf '%s\n' 'STOP: installer apply refused; keep both timers disabled.' >&2
     fi
     exit 1
   fi

   /usr/bin/python3 -I -S -B "$installer" --check || {
     printf '%s\n' 'STOP: installed binding check refused; preserve files and keep timers disabled.' >&2
     exit 1
   }
   ```

   In the same authorized confirmation context, the sequencer's direct preflight can report Daily mode, epoch, observer status, and the selected Paper profile. Use `--nightly --backup-profile daily-simulation --preflight` with the confirmed application, tool, config and date pins, `--stopped-worker-from-commit "$app"`, and `--state-dir /var/lib/lagrange/backup-state/nightly-simulation`. Its complete arguments are the same as the [attended sequencer](../runbooks/production-release-and-backup.md#phase-4-pre-upgrade-backup). The scheduler and installer still verify their own pins, credentials, and history.

4. During the approved date's 02:15–02:46 KST start window, run `systemctl start lagrange-production-backup.service` once. Observe the date's protected result and same-revision complete set. Require the isolated capture restore and separate isolated verification, then confirm the captured API, simulation and Daily cohort and observer recovered. Compare the original Daily mode and epoch again after writer health checks. Capture can consume up to the installed 13-hour systemd timeout. Agree how long the operator can attend before starting. The manual start does not enable either timer.
5. If an attempt fails, retain the claim, result, progress, originals and any pending handoff. Exhaustion after service drain can leave Daily OFF. Use the [attended Daily recovery](../runbooks/production-release-and-backup.md#nightly-backup-after-daily-first-session-rebind) with the attempt's original pins and date directory. `--apply --step recover --backup-profile daily-simulation` checks the recovered cohort and cannot enable Daily. Acknowledge only after the scheduler can verify recovery. If a manual recovery advances the Daily epoch, keep that evidence separate from continuity at the captured epoch.
6. If the configuration change must be rolled back and history is settled, keep both timers disabled. Before a new unit was published, a JSON-only staged rollback may restore the saved old JSON with its exact mode and hash; keep the retired stale drop-in retired. After a new unit was published, do not restore old JSON first: retire the new binding with the current installer while its new canonical config still matches, then restore the saved old JSON. On `PUBLISHED_CHECK_REQUIRED`, preserve the exact published drop-in and new JSON, then run the matching installed `--check`; do not roll back the JSON. On `RETIRED_CHECK_REQUIRED`, preserve the retired bytes and repeat `--retire` with the same pins before changing config. Stop if either exact check refuses. The old executable binding is stale on `6ecd3ff6`.
7. Track the weekly verifier separately. Its unit targets the legacy configuration and archive root. Its `--verify-latest` action starts an isolated restore and rewrites a verification marker. A legacy weekly result cannot attest the current combined archive. The supported current combined restore is the nightly sequencer's verification step while it still holds the same-release stopped handoff.

## Verification and pending evidence

The current release and the checkout agree byte for byte under `scripts/ops` and `deploy/systemd`. The tests passed 39 nightly scheduler and installer cases, 95 sequencer cases, 26 simulation backup cases, and 89 Paper backup cases. They cover stale-unit retirement, history preservation, capacity refusal before drain, isolated-verify command sequencing, and same-cohort recovery with fixtures. A separate synthetic inventory check confirmed mixed-archive byte accounting and rejection of a malformed completion marker. The shell blocks passed `bash -n`.

For this revision, the corrected inventory Python and both shell snippets were extracted from this document, syntax-checked, and run in a rootless user-namespace fixture with temporary overlays for `/etc`, `/opt`, `/srv`, and `/var`. Mixed Daily, Paper, and legacy latest targets and a legacy-only archive reported their format-specific sizes. Scheduler/release lock conflicts, a missing noncreating release lock, and unresolved history all refused before output. Preflight/apply refusals stopped the sequence; `PUBLISHED_CHECK_REQUIRED` ran only the matching check and stopped whether that check passed or refused. Fixture side effects were limited to `/tmp` staging files and namespace temporary filesystems; production paths were never mounted writable.

```bash
git diff --exit-code 6ecd3ff6..HEAD -- scripts/ops deploy/systemd
python3 -B -m unittest discover -s scripts/ops -p 'test_*nightly*backup.py'
python3 -B -m unittest discover -s scripts/ops -p 'test_preupgrade_simulation_backup.py'
python3 -B -m unittest discover -s scripts/ops -p 'test_owner_beta_simulation_backup.py'
python3 -B -m unittest discover -s scripts/ops -p 'test_owner_beta_paper_backup.py'
```

Production coverage is limited to the readback above. The protected inventory, byte ceiling and time approval, current preflight, actual capture and restore, and recurrence are pending. The Owner confirmed the December 9 recommendation and both R4 tables on December 10. The three-session operating check remains open.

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
| Free bytes | The initial check saw 42,991,919,104 bytes on `/` and 445,822,668,800 bytes on Docker's `/data` filesystem. The later inventory below measures the protected directories directly. |
| Retention authority | The 40 GiB grant expired after 12/04. The last documented combined inventory was 10 sets and 25.82 GiB on 12/06. It already exceeded the old 20 GiB cap. The [12/07 backup and restore](2026-12-04-daily-replay-cpu.md#12월-7일-운영-전환과-재시작) used application `bd187025` before the switch. Its location and size were outside this readback. |
| Initial unprivileged read | The survey account could read unit state but could not inspect the protected archive or nightly configuration. The later [Owner inventory](#december-10-inventory-and-capacity-decision) records the retained bytes, current free space and existing configuration. Current maintenance compatibility and the live preflight remain open. |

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

### December 10 inventory and capacity decision

At about 15:36 KST, the Owner ran the inventory against installed `6ecd3ff619e7432a3d6c429845ea1e910c94745c`. The old application and tool both pin `52afdd84281de2adf724ed943cb91e26e9547287`. The old tool manifest is `sha256:518d6c7bf9a8500ccb384290a6233909ba8f4c65da65c29b295f5f7b29c5172b`. Both old first-session pins and the current installed configuration say 2026-11-26. The December 7 post-switch DB read also reported November 26. The live binding for this attempt still needs the current tool's check. The inventory found no claim for December 10. [December 7 DB readback](2026-12-04-daily-replay-cpu.md#12월-7일-운영-전환과-재시작)

At 21:51:24 KST on December 10, a repeatable-read, read-only DB check found
exactly one `etf11` control row with row-level security inactive for the
reader. It reported `first_auto_session=2026-11-26`, enabled epoch 6, and the
expected trigger version. The installed revision was `6ecd3ff6` before and
after the check. The date matched the earlier installed configuration
inventory. The native tool's protected-configuration and role checks and the
full preflight remain open.

| Measured item | Result |
| --- | --- |
| Retained in the nightly root | 10 combined sets totaling 27,722,352,442 bytes. No Paper or other recognized sets in this root. |
| Latest and largest set | December 6 at 04:50:21 KST, 3,009,369,153 bytes, including a 2,987,459,984-byte encrypted file bundle and a 21,847,504-byte encrypted database dump. |
| Encrypted archive filesystem | 444,704,276,480 bytes available. The archive is under `/srv/backups/lagrange-r4-validation`, an existing mount backed by `/data`. Docker also uses `/data`. |
| Protected scheduler state filesystem | 43,124,985,856 bytes available on `/`. This leaves 10,912,731,136 bytes above the 32,212,254,720-byte floor. |
| Protected retention values | `MAX_TOTAL_BYTES=42949672960`, `MIN_FREE_BYTES=32212254720`, `MIN_KEEP=3`, `RETENTION_DAYS=14`. The 40 GiB authority expired December 4. |
| Live application database | 74,946,239 bytes at 15:13 KST. The measurement excludes the isolated cluster's full allocation, restore WAL and temporary files. |

**Keep the run on hold.** The stale unit cannot run against the current release. The 20 GiB baseline cap is already below the retained bytes. Adding a set the size of the latest would bring the total to 30,731,721,595 bytes. That scenario gives neither a bound for the next set nor an authorized cap. The last combined set establishes the legacy-empty path at that capture. It does not establish the current Paper history. Paper CLOSED and the absence of Paper archives do not distinguish `LEGACY_EMPTY` from `CONFIGURED_OFF`. The unprivileged readback could verify mount topology and unit state. The protected Paper history, Daily control binding, and current maintenance package remained inaccessible. The old package manifest binds the old application and cannot validate against the current application. [Nightly Paper selector](../../scripts/ops/lib/owner-beta-paper-backup.py#L3400) · [Tool validation](../../scripts/ops/lib/production-backup-tool.py#L75)

| Installed path | Where peak space is used |
| --- | --- |
| `LEGACY_EMPTY` | The backup filesystem holds the source dump and uncompressed file bundle, staged ciphertext, decrypted dump and bundle, extracted tree, and bind-mounted verifier `PGDATA`. The archive format counts both logical aliases of the historical input. Publication renames the staged set in place. The later independent restore uses the complete set after the capture scratch exits. The state filesystem holds the date journal and recovery state. |
| `CONFIGURED_OFF` | The fixed date directory on `/` holds the selected Paper projection, source spools, source ciphertext and both capture restore trees at the second restore's peak. Each tree contains decrypted members, extracted files, `clone.dump`, its `guest.dump` copy, and bind-mounted `clone-data` with WAL. The first restore container is removed before the second starts. Its files and `PGDATA` remain until the capture owner closes. The separate publication copy lives in the archive root. The later independent restore runs in a fresh workspace against the published set after capture cleanup. This route runs three PostgreSQL restores in total. |

Neither verifier stores `PGDATA` in a Docker-managed volume. The Daily verifier uses tmpfs for `/tmp` and to cover the image's declared volume. Paper covers its image volume with tmpfs and bind-mounts its clone data and socket. Container bookkeeping and any applicable logs use Docker's filesystem. The scheduler pins the configured-OFF workspace to the date claim, so the larger archive mount already serves the legacy scratch path and the Paper publication copy. The installed configured-OFF path offers no way to select that mount as restore scratch. [Legacy capture and restore](../../scripts/ops/lib/owner-beta-daily-backup.py#L939) · [Legacy database mounts](../../scripts/ops/lib/owner-beta-daily-backup.py#L499) · [Fixed date workspace](../../scripts/ops/lib/owner-beta-daily-backup.py#L1519) · [Paper package and cleanup](../../scripts/ops/lib/owner-beta-paper-backup.py#L1022) · [Paper capture and publication verification](../../scripts/ops/lib/owner-beta-paper-backup.py#L3459)

At the December 10 close, the installed `capacity_scope` read stable committed manifest samples through the producer's nonroot, read-only mount. Across the 16:30 collection, the projected `kis` descriptor count for native `CONFIGURED_OFF` Paper restore BEGIN rose from 5,445 to 5,548 against a limit of 5,632. The post-run manifest held 87 batches across 85 dates with 5,272 files. One additional date with one 100-file batch would add 103 descriptors, bringing the projection to 5,651. The `LEGACY_EMPTY` path and ordinary ETF collection fall outside this restore check. The selected live profile, peak disk headroom and an actual restore still require separate evidence. [Descriptor calculation](../../scripts/ops/kis-calendar-coverage.py#L331) · [Native restore limit](../../crates/job-queue/src/owner_beta/paper/operations/protected/archive.rs#L70)

### 17:54 KST configured-OFF capacity lower bound

At 17:54:10 KST on December 10, a metadata-only sample on installed `6ecd3ff6` used the existing Daily producer and admitter, at their default nonroot UIDs. The readback checked that each bind mount was read-only and pointed to the matching host subtree. The producer read `admitted` and `frontiers` as UID 10002. The admitter read `candidates` as UID 10003. Two passes agreed on 630 unique single-link regular files. The sample retained aggregate sizes only. It did not open file payloads, use sudo, or access the backup archive. [Installed reader mounts](../../deploy/compose/compose.owner-beta-daily.yml#L39)

| Daily subtree | Files | Logical bytes |
| --- | ---: | ---: |
| `admitted` | 280 | 1,103,326,322 |
| `frontiers` | 140 | 134,813,945 |
| `candidates` | 210 | 1,103,225,648 |
| **Total** | **630** | **2,341,365,915** |

Both installed profiles select the full Daily class. The Paper provider filter applies only to Raw. On the configured-OFF path, the date workspace holds the source plaintext spool and two distinct restore packages. The spool is sealed with `fsync`. The second verification creates a separate decrypted bundle and extraction tree while the first package's files remain. The restore writer creates each file, writes its bytes and calls `fsync`. The capture owner cleans up the trees after the second verification. [Daily root selection](../../scripts/ops/lib/owner-beta-daily-backup.py#L147) · [Paper selection](../../scripts/ops/lib/owner-beta-paper-backup-selection.py#L918) · [Spool sealing](../../scripts/ops/lib/owner-beta-paper-backup.py#L2580) · [Restore package placement](../../scripts/ops/lib/owner-beta-paper-backup.py#L758) · [Capture and re-verification](../../scripts/ops/lib/owner-beta-paper-backup.py#L3499) · [Dense extraction](../../scripts/ops/lib/owner-beta-daily-backup-files.py#L705) · [Capture cleanup](../../scripts/ops/lib/owner-beta-paper-backup.py#L3122)

The date workspace was on writable ext4 at `/`, with a 4,096-byte allocation unit. Round the aggregate payload down for each of the three plaintext streams, and round each file down separately for each extracted tree. This gives `3 × 2,341,363,712 + 2 × 2,340,241,408 = 11,704,573,952` bytes. The larger free-space reading was **42,985,226,240 bytes**. After the **32,212,254,720-byte** floor, **10,772,971,520 bytes** remained. The selected files alone exceeded that headroom by at least **931,602,432 bytes**. This bound excludes ciphertext, Raw, PostgreSQL, bundle framing and allocation overhead. Even allowing every file to lose up to 4,095 bytes to rounding, the aggregate size and count alone prove a shortfall of at least 928,694,272 bytes. [Date workspace binding](../../scripts/ops/lib/owner-beta-daily-backup.py#L1519)

**If the live profile is `CONFIGURED_OFF`, the installed workspace could not accommodate the run at that sample.** Keep both timers disabled and retain the 30 GiB floor. At 17:54 KST the live profile still needed confirmation. The later database snapshot below narrows the next preflight. If configured-OFF is confirmed, decide whether to provide more workspace headroom or approve a supported change to the restore workspace, then size the complete run. Another capacity read is unnecessary to establish this sampled shortfall. If legacy-empty is confirmed, assess its archive-filesystem peak and retention separately. The live profile, current tool compatibility, complete peak and restore outcome remain open.

### 18:48 KST Paper database profile evidence

At 18:48:17 KST on December 10, the coordinator used the installed `6ecd3ff6` release's existing local-socket database operations route in a repeatable-read, read-only transaction. With row-level security inactive for all five tables, the query returned `false` for the `etf11` control row and `false` for operation history as defined by migration 0068. A separate read-only transaction verified that the installed 0068 file's SHA-384 matched the successful migration ledger row and that the SHA-256 of the exact SQL function body matched live `pg_proc.prosrc` for `public.inspect_owner_beta_paper_operation_v1(uuid,uuid,integer)`. The readback did not invoke that function or the native operation and returned no account values. The installed release has no later migration that replaces the inspect function. [Installed SQL predicate](../../migrations/0068_owner_beta_paper_operations_v1.up.sql#L726)

The Boolean query below reproduces the database part of the observation through the existing authorized local-socket session. If it returns no row, or errors, the check gives no absence evidence. Both columns must be `false`.

```sql
BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;

SELECT EXISTS (
    SELECT 1
    FROM public.owner_beta_paper_control
    WHERE id = 'etf11'
) AS paper_control_present,
EXISTS (
    SELECT 1 FROM public.owner_beta_paper_operations
    UNION ALL
    SELECT 1 FROM public.owner_beta_paper_operation_observations
    UNION ALL
    SELECT 1 FROM public.owner_beta_paper_recovery_grants
    UNION ALL
    SELECT 1
    FROM public.owner_beta_paper_events
    WHERE kind IN ('DRAIN_STARTED', 'OFF', 'RESTORED_OFF', 'RECOVERY_AUTHORIZED')
) AS paper_operation_history_present
WHERE NOT pg_catalog.row_security_active('public.owner_beta_paper_control'::pg_catalog.regclass)
  AND NOT pg_catalog.row_security_active('public.owner_beta_paper_operations'::pg_catalog.regclass)
  AND NOT pg_catalog.row_security_active('public.owner_beta_paper_operation_observations'::pg_catalog.regclass)
  AND NOT pg_catalog.row_security_active('public.owner_beta_paper_recovery_grants'::pg_catalog.regclass)
  AND NOT pg_catalog.row_security_active('public.owner_beta_paper_events'::pg_catalog.regclass);

ROLLBACK;
```

For this database snapshot, the installed inspect function's empty probe would return a null account and `history_present=false`. The parser marks an account configured only if that page contains a non-null account ID. The native inventory also checks local markers, the epoch floor, and witness consistency. Only an empty combined inventory selects `LEGACY_EMPTY`. Otherwise the selector requires a configured account and refuses this unconfigured snapshot. **Plan for `LEGACY_EMPTY` or a refusal.** The database snapshot excludes `CONFIGURED_OFF` at 18:48:17, and a later database change could change the result. The earlier configured-OFF disk and descriptor constraints remain relevant if that profile becomes applicable. [Native parser](../../scripts/ops/lib/owner-beta-paper-operations.py#L5234) · [Local and database history](../../scripts/ops/lib/owner-beta-paper-operations.py#L2178) · [Profile selector](../../scripts/ops/lib/owner-beta-paper-backup.py#L3384)

A separate read at about 18:46 KST reported `pg_database_size(current_database()) = 76,306,111` bytes. This measures the physical database. Dump size and isolated restore peak remain unmeasured.

### 18:50–18:51 KST legacy-empty file sizing

A separate operator sample used the running `6ecd3ff6` readers' default nonroot UIDs and inspected read-only binds. Two metadata walks agreed for each sampled class. The helper returned aggregate counts and sizes without reading payloads. Two Raw entries or subtrees could not be traversed. The samples were taken without a publication fence, so capture can see a different tree and perform additional validation.

| Sampled file group | File entries | Logical bytes |
| --- | ---: | ---: |
| Reachable Raw | 17,430 | 860,301,746 |
| Curated | 272 | 1,703,830 |
| Daily candidates, admitted and frontiers | 630 | 2,341,365,915 |
| Daily producer and admitter historical views | 4 | 15,350,206 |
| Historical input under both archive aliases | 8 | 27,274,494 |
| Mounted Daily config, Daily policy and Simulation config | 3 | 4,849 |
| **Sampled subtotal** | **18,347** | **3,246,001,040** |

The installed combined writer walks the full Raw, Curated and Daily roots. The two Daily historical views sit inside the Daily class. The writer separately includes the full historical input under both `base/` and `simulation_input/`, and the verifier requires the two aliases to match. The alias row counts four observed files twice to reflect that layout. [Combined roots](../../scripts/ops/lib/owner-beta-daily-backup.py#L147) · [Alias check](../../scripts/ops/lib/owner-beta-daily-backup.py#L1260)

- Allow **426,533 bytes** for known unsampled non-Raw metadata. This budgets two Daily checkpoints at 16,384 bytes each and two empty lock files, the 83- and 93-byte reader floors, the Simulation receipt and completion marker at 65,536 and 65 bytes, the release manifest at 65,536 bytes, and the Simulation reader and approval registry at 308 and 262,144 bytes. The three sampled mounted files are already in the subtotal. This allowance covers those named leaves. The Daily shape check precedes capture and other unmeasured bytes can still enter the selected tree. [Daily state checks](../../scripts/ops/lib/owner-beta-daily-release.py#L401) · [Daily checkpoint read limit](../../scripts/ops/lib/owner-beta-daily-release.py#L240) · [Simulation metadata limits](../../scripts/ops/lib/owner-beta-simulation-release.py#L23) · [Approval registry limit](../../scripts/ops/lib/owner-beta-simulation-operations.py#L140)
- File-bundle framing adds at most **67,108,907 bytes** to one successful bundle. This is the 64 MiB manifest maximum plus the 35-byte magic and the 8-byte length field. Directory records count within the manifest. [Bundle writer](../../scripts/ops/lib/owner-beta-daily-backup-files.py#L522) · [Manifest limit](../../scripts/ops/lib/owner-beta-daily-backup-files.py#L200)
- A **hypothetical 40 GiB cap** minus the retained 27,722,352,442 bytes, the sampled subtotal and the two allowances leaves **11,913,784,038 bytes** for the unreadable Raw entries or subtrees, the dump, audit and set metadata, encryption overhead and growth. These remaining terms have no measured combined bound. The last 40 GiB approval has expired. [Publication byte check](../../scripts/ops/lib/owner-beta-daily-backup.py#L1452)
- The measured files contribute an estimated **13,033,566,896 bytes** (about 13.03 GB) to overlapping archive scratch. Count their logical sizes in the source, encrypted and decrypted bundles, plus 3,295,563,776 bytes for the extracted files rounded up individually to 4,096-byte blocks. This estimate excludes framing, encryption overhead, directories, omitted files, allocation overhead for the bundle copies, the dump and verifier PostgreSQL storage. The complete peak and inode demand remain open. [Archive scratch placement](../../scripts/ops/lib/owner-beta-daily-backup.py#L411) · [Capture and verification overlap](../../scripts/ops/lib/owner-beta-daily-backup.py#L933) · [Extraction and database restore](../../scripts/ops/lib/owner-beta-daily-backup.py#L1001)

## December 11 installation, preflight, and rebind

- At 01:09 KST the Owner's protected lookup found no matching application
  receipt in its search scope. At 01:18 the Owner reported
  `R2_TOOL: INSTALLED_VERIFIED` for installed `6ecd3ff6`. The coordinator
  reproduced the 284-file manifest and matched all 9,499,356 source bytes
  against the installed release. Isolated first install, repeat, and native
  `verify-backup-tool` passed. Held-lock and tamper fixtures refused.
  At 01:18:50 both backup timers were inactive and disabled, and PostgreSQL
  was healthy.
  [Installed manifest verifier](https://github.com/sihioov/Lagrange/blob/6ecd3ff619e7432a3d6c429845ea1e910c94745c/scripts/ops/lib/production-backup-tool.py#L75-L103) ·
  [Native tool check](https://github.com/sihioov/Lagrange/blob/6ecd3ff619e7432a3d6c429845ea1e910c94745c/scripts/ops/lib/owner-beta-simulation-operations.py#L1911-L1932).
- At 01:41 the coordinator matched earlier systemd starts to dated PASS
  records using monotonic journal time. Start to PASS took 385.4 seconds
  on December 2 and 369.8 seconds on December 4. Those are total runtimes.
  Service downtime was unmeasured.
- At 11:23 the production preflight for the installed release passed with
  temporary configuration and selected `LEGACY_EMPTY`. It verified
  November 26 as the first Daily session, Daily epoch 6, running Simulation
  and Owner V2 services, and an active observer. The prior nightly binding
  still pointed to `52afdd84` at that check. Both process exits were zero.
- At 11:43 two full Raw metadata walks agreed, including the two directories
  omitted from the earlier sample. They counted 8,411 directories, 17,452
  files, 860,303,852 logical bytes and 907,911,168 bytes rounded by file to
  the filesystem allocation unit. The archive had 411,222,953,984 bytes
  above the 30 GiB floor. Ten sets used 27,722,352,442 bytes. The Owner
  delegated the decision for one staffed December 12 run with a 40 GiB total
  retention cap and the 30 GiB floor.
- At 12:57 the first rebind stopped at `RETIRE_DESTINATION_EXISTS` before
  replacing the canonical configuration, reloading systemd or starting the
  backup. The old copies were distinct files with identical bytes. After
  the Owner delegated their disposition, an isolated check verified that
  the preservation step and native retirement kept both copies intact.
  At 13:31:35 the retry verified the current-release binding and
  preservation of both copies. The unit was idle, the observer was active,
  and both backup timers remained inactive and disabled.
  [Installed retirement check](https://github.com/sihioov/Lagrange/blob/6ecd3ff619e7432a3d6c429845ea1e910c94745c/scripts/ops/install-nightly-simulation-backup.py#L286).

## December 12 attended backup and recovery

The coordinator confirmed attendance at 02:07 KST. The dated preflight selected
`LEGACY_EMPTY` on installed `6ecd3ff6` with Daily epoch 6 and 10 retained sets.
Available space before capture was 443,435,110,400 bytes on the archive
filesystem and 41,425,838,080 bytes on the state filesystem, both above
the 30 GiB floor.

The systemd journal recorded one start at **02:15:00 KST** and the dated
`NIGHTLY_BACKUP: PASS` and successful unit completion at **02:26:10 KST**.
The terminal returned `VERIFIED` with both isolated restores passed and both
exit codes zero. It checked the dated claim and recovery state. The new set
was 3,333,004,241 bytes. All ten earlier sets remained at their original
sizes. The 11 sets totaled 31,055,356,683 bytes against the 40 GiB cap.

At 02:26:19 KST all seven monitored services were running and healthy.
The API and simulation runner restarted with new containers. The other
five, including PostgreSQL, retained theirs. All six application images
matched the installed revision, and Daily returned at epoch 6. The backup
unit was idle, both automatic backup timers were disabled and inactive,
and the service-status timer was active. This completes the single staffed
backup, both isolated restores, and service recovery.

## Size one staffed run

If the Owner authorizes a run, record the exact cap in bytes, the free-space floor, one KST date and approved start window, and the time allowed for restore and operator recovery. Keep both timers disabled. A one-date grant limits downtime and accumulation. A recurring grant needs a retention policy and a separate authorization to enable the timer. Leaving both disabled preserves the archive while its recovery point continues to age.

- Use the applicable retained-byte total and the latest comparable set's measured size as a baseline for the next complete set. Estimate growth since that set before choosing the cap. The required cap is retained bytes plus the estimated complete new set, including its marker and metadata. The combined legacy-empty route requires its own root. The configured-OFF route counts Paper, Daily, Simulation and legacy sets in its selected root.
- Budget the legacy peak on the archive filesystem. Use one plaintext set, one ciphertext set, one decrypted set, one extracted tree and one PostgreSQL restore footprint. Budget the configured-OFF peak on the scheduler state filesystem. Use one source plaintext set and ciphertext set, two decrypted sets, two extracted trees, two extra guest dump copies, two PostgreSQL data footprints, and the separate Paper projection and restore journals. Budget the staged publication copy on the archive filesystem at the same time. Each estimate needs an allowance for allocation overhead, WAL, temporary files and source growth.
- `MIN_FREE_BYTES` applies to the archive root in both profiles. The configured-OFF preflight and package also check it on the date workspace. The legacy profile has no separate configured floor check for its state journal. Keep the same operational floor on both filesystems. The checks sample free space before or during selected writes. They do not reserve the full peak or impose a PostgreSQL disk quota. Account for free inodes and shared Docker use when checking the operational margin. [Legacy space checks](../../scripts/ops/lib/owner-beta-daily-backup.py#L399) · [Configured-OFF space checks](../../scripts/ops/lib/owner-beta-paper-backup.py#L3411)
- Both nightly paths check the exact staged total before publication and keep the completed sets. Publication changes the `latest` pointer. The legacy path also replaces its mutable status metrics, so the metrics path can be separately named in the new pinned configuration if its old contents need to be retained. The older retention age and minimum count do not prune either nightly path. [Legacy capacity check](../../scripts/ops/lib/owner-beta-daily-backup.py#L1452) · [Paper publication check](../../scripts/ops/lib/owner-beta-paper-backup.py#L537)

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

   In the same authorized confirmation context, the sequencer's direct preflight can report Daily mode, epoch, observer status, and the selected Paper profile. Use `--nightly --backup-profile daily-simulation --preflight` with the confirmed application, tool, config and date pins, `--stopped-worker-from-commit "$app"`, and `--state-dir /var/lib/lagrange/backup-state/nightly-simulation`. Its complete arguments are the same as the [attended sequencer](../runbooks/production-release-and-backup.md#phase-4-pre-upgrade-backup). The scheduler and installer still verify their own pins, credentials, and history. For `CONFIGURED_OFF`, retain the origin check from preflight through recovery. If a live witness is active, its original `ARMED` slot must cover the backup lease and dispatch margin. [Configured-OFF witness requirements](../runbooks/owner-beta-paper.md)

4. During the approved date's 02:15–02:46 KST start window, run `systemctl start lagrange-production-backup.service` once. Observe the date's protected result and same-revision complete set. Require the capture restore checks and the separate isolated verification of the published set. Confirm that the captured API, simulation and Daily cohort and observer recovered. Compare the original Daily mode and epoch again after writer health checks. The systemd timeout is 13 hours for the whole service. Agree how long the operator can attend before starting. The manual start does not enable either timer.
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

The 15:36 inventory supersedes the initial capacity readback. Twelve inspected source and unit files matched the installed application byte for byte. A private, unprivileged fixture checked that a size-only pass matched the installed bundle writer's length on synthetic data. It counted both aliases, excluded an unselected Raw provider, and rounded file allocations without reading file contents in the size pass. The fixture establishes the sizing method on synthetic inputs.

The December 10 Paper snapshot narrowed the preflight to legacy-empty or
refusal. The [December 11 preflight and rebind](#december-11-installation-preflight-and-rebind)
confirmed the installed tool, profile, and Daily pins. The [December 12 receipt](#december-12-attended-backup-and-recovery)
closes the dated capture, both isolated restores, and recovery. The daily
and weekly backup timers remain disabled. The Owner confirmed the December 9
recommendation and both R4 tables on December 10. The broader three-session
operating check remains open.

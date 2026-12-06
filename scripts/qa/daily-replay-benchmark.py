#!/usr/bin/env python3
"""Measure Daily Producer and Admitter on one synthetic, hosted replay fixture."""

import argparse
import datetime as dt
from dataclasses import dataclass
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import runpy
import selectors
import shutil
import signal
import statistics
import subprocess
import tempfile
import time
import uuid


ROOT = Path(__file__).resolve().parents[2]
BASELINE = "1ec17d16e9ccda6aba56265133fca003463e8d72"
DB_PORT = 55438
OWNER = "00000000-0000-4000-8000-000000000001"
GROUP = 10001
USERS = {"producer": 10002, "admitter": 10003}
KST = dt.timezone(dt.timedelta(hours=9))
SAMPLES = 5

planner = runpy.run_path(str(ROOT / "scripts/ops/lib/owner-beta-daily-wholeflow-fixture.py"))
SYMBOLS = planner["SYMBOLS"]
ACTIONS = planner["ACTIONS"]
ENTITLEMENT = "fixture-only:synthetic-daily-replay-benchmark"
canonical = planner["canonical"]
digest = planner["digest"]
FIRST = planner["FIRST"]
START = planner["START"]


def trading_dates(count):
    day = FIRST
    sessions = []
    while len(sessions) < count:
        if day.weekday() < 5:
            sessions.append(day)
        day += dt.timedelta(days=1)
    return sessions


def raw_files(sessions, eligible):
    """Form source bytes equivalent in shape to incremental read-only collection."""
    if not sessions or sessions[-1] > eligible or (eligible - START).days >= 370:
        raise RuntimeError("synthetic calendar lies outside the supported date range")
    files = {}
    manifest = {"kis": [], "kis-calendar": []}

    def batch(provider, day, requests):
        owner = uuid.UUID(OWNER)
        batch_id = str(uuid.uuid5(owner, provider + ":" + day.isoformat()))
        prefix = f"provider={provider}/market=kr/date={day}/batch={batch_id}"
        entries = []
        for kind, name, path, tr_id, query, body in requests:
            content = canonical(body)
            files[f"{prefix}/{name}"] = content
            entries.append({
                "kind": kind, "file_name": name, "content_hash": digest(content), "size_bytes": len(content),
                "request": {
                    "endpoint": "/uapi/domestic-stock/v1/" + path,
                    "query": query,
                    "headers": [["appkey", "[REDACTED]"], ["appsecret", "[REDACTED]"],
                                ["authorization", "[REDACTED]"], ["tr_cont", ""], ["tr_id", tr_id]],
                    "mode": "credentialed",
                },
                "response_continuation": "E" if kind == "corporate_actions" else None,
                "copied_from": None,
            })
        record = canonical({
            "batch_id": batch_id, "provider": provider, "market": "kr", "date": day.isoformat(),
            "retrieved_at": f"{day}T07:30:00Z", "mode": "credentialed",
            "entitlement_reference": ENTITLEMENT, "files": entries,
        })
        files[f"{prefix}/batch.json"] = record
        manifest[provider].append(record + b"\n")

    previous = START
    for index, day in enumerate(sessions):
        compact = day.strftime("%Y%m%d")
        requests = []
        for symbol in SYMBOLS:
            requests.append((
                "bars", f"bar-{symbol}.json", "quotations/inquire-daily-itemchartprice", "FHKST03010100",
                [["FID_COND_MRKT_DIV_CODE", "J"], ["FID_INPUT_ISCD", symbol],
                 ["FID_INPUT_DATE_1", compact], ["FID_INPUT_DATE_2", compact],
                 ["FID_PERIOD_DIV_CODE", "D"], ["FID_ORG_ADJ_PRC", "1"]],
                {"rt_cd": "0", "output1": {"prdt_name": "SYNTHETIC_REPLAY"}, "output2": [{
                    "stck_bsop_date": compact, "stck_oprc": "100", "stck_hgpr": "160", "stck_lwpr": "90",
                    "stck_clpr": str(100 + index), "acml_vol": "200", "acml_tr_pbmn": str((100 + index) * 200),
                }]},
            ))
            requests.append((
                "reference", f"ref-{symbol}.json", "quotations/inquire-price", "FHKST01010100",
                [["FID_COND_MRKT_DIV_CODE", "J"], ["FID_INPUT_ISCD", symbol]],
                {"rt_cd": "0", "output": {"stck_shrn_iscd": symbol}},
            ))
            for label, path, tr_id, extras in ACTIONS:
                requests.append((
                    "corporate_actions", f"corporate-actions-{label}-{symbol}-page-01.json", "ksdinfo/" + path, tr_id,
                    [["F_DT", previous.strftime("%Y%m%d")], ["T_DT", compact],
                     ["SHT_CD", symbol], ["CTS", ""], *extras],
                    {"rt_cd": "0", "output1": []},
                ))
        batch("kis", day, requests)
        previous = day + dt.timedelta(days=1)

    days = [START + dt.timedelta(days=index) for index in range((eligible - START).days + 1)]
    batch("kis-calendar", eligible, [(
        "calendar", "calendar.json", "quotations/chk-holiday", "CTCA0903R",
        [["BASS_DT", eligible.strftime("%Y%m%d")], ["CTX_AREA_FK", ""], ["CTX_AREA_NK", ""]],
        {"rt_cd": "0", "output": [
            {"bass_dt": day.strftime("%Y%m%d"), "opnd_yn": "Y" if day in sessions else "N"}
            for day in days
        ]},
    )])
    for provider, records in manifest.items():
        prefix = f"manifests/provider={provider}/market=kr"
        files[f"{prefix}/commit.lock"] = b""
        files[f"{prefix}/manifest.jsonl"] = b"".join(records)
    return files


def directory(path, uid, gid, mode):
    path.mkdir(mode=mode, exist_ok=True)
    os.chown(path, uid, gid)
    path.chmod(mode)


def write(path, contents, uid, gid, mode):
    with path.open("xb") as file:
        file.write(contents)
    os.chown(path, uid, gid)
    path.chmod(mode)


def digest_tree(path):
    aggregate = hashlib.sha256()
    count = size = 0
    for file in sorted(path.rglob("*")):
        if not file.is_file():
            continue
        data = file.read_bytes()
        aggregate.update(canonical([file.relative_to(path).as_posix(), len(data), digest(data)]))
        count += 1
        size += len(data)
    return {"files": count, "bytes": size, "sha256": "sha256:" + aggregate.hexdigest()}


def git_sha(ref):
    return subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"],
        cwd=ROOT, stderr=subprocess.DEVNULL, text=True,
    ).strip()


def candidate_commit(value):
    if not re.fullmatch(r"[0-9a-f]{40}", value):
        raise argparse.ArgumentTypeError("use a full lowercase 40-character candidate commit SHA")
    try:
        resolved = git_sha(value)
    except subprocess.CalledProcessError as error:
        raise argparse.ArgumentTypeError("candidate commit is unavailable in this checkout") from error
    if resolved != value:
        raise argparse.ArgumentTypeError("candidate SHA must identify a commit directly")
    return resolved


def source_copy(commit, path):
    path.mkdir()
    with subprocess.Popen(["git", "archive", commit], cwd=ROOT, stdout=subprocess.PIPE) as archive:
        subprocess.run(["tar", "-x", "-C", path], stdin=archive.stdout, check=True)
        if archive.wait() != 0:
            raise RuntimeError("could not extract benchmark source")


def prepare(scratch, candidate=None):
    candidate = candidate or git_sha("HEAD")
    baseline = git_sha(BASELINE)
    if baseline == candidate or not re.fullmatch(r"[0-9a-f]{40}", candidate):
        raise RuntimeError("benchmark requires distinct baseline and candidate revs")
    variants = {}
    for variant, commit in (("baseline", baseline), ("candidate", candidate)):
        source = scratch / (variant + "-source")
        base = scratch / (variant + "-base")
        source_copy(commit, source)
        result = subprocess.check_output([
            "python3", ROOT / "scripts/qa/daily-replay-benchmark-base.py",
            "--source-copy", source, "--historical-root", base,
        ])
        subprocess.run(["python3", ROOT / "scripts/qa/instrument-daily-replay.py", source], check=True)
        instrumented_sql = source / "crates/job-queue/src/owner_beta/runner/daily_admission.rs"
        receipt_phases = re.findall(r'::stage\("(receipt_[a-z_]+)"\)', instrumented_sql.read_text())
        baseline_phases = ["receipt_query", "receipt_guard", "receipt_commit", "receipt_release"]
        custody_phases = ["receipt_query", "receipt_guard", "receipt_custody", "receipt_commit", "receipt_release"]
        if (receipt_phases not in (baseline_phases, custody_phases)
                or variant == "baseline" and receipt_phases != baseline_phases):
            raise RuntimeError(f"unexpected receipt instrumentation for {variant}: {receipt_phases}")
        variants[variant] = {
            "commit": commit, "pins": json.loads(result), "base": digest_tree(base),
            "receipt_phases": receipt_phases,
        }
    if any(variants["baseline"][key] != variants["candidate"][key] for key in ("pins", "base")):
        raise RuntimeError("source copies produced different historical inputs")
    (scratch / "variants.json").write_bytes(canonical(variants))


def compile_binaries(scratch, *, candidate_only=False):
    variants = json.loads((scratch / "variants.json").read_bytes())
    selected = ("candidate",) if candidate_only else ("baseline", "candidate")
    for variant in selected:
        target = scratch / (variant + "-target")
        # Cargo may reuse workspace-relative fingerprints across git archives
        # with historical mtimes. Remove that possibility at the target boundary.
        if target.exists():
            raise RuntimeError(f"build target already exists for {variant}")
        subprocess.run([
            "cargo", "+1.97.1", "build", "--release", "--locked", "--package", "job-queue",
            "--bin", "owner-beta-runner",
        ], cwd=scratch / (variant + "-source"), env={
            **os.environ, "CARGO_TARGET_DIR": str(target),
            "CARGO_BUILD_JOBS": "2", "CARGO_INCREMENTAL": "0",
        }, check=True)
        executable = scratch / variant
        shutil.copyfile(target / "release/owner-beta-runner", executable)
        executable.chmod(0o755)
        variants[variant]["binary_sha256"] = digest(executable.read_bytes())
    if not candidate_only and variants["baseline"]["binary_sha256"] == variants["candidate"]["binary_sha256"]:
        raise RuntimeError("paired release builds unexpectedly produced identical executables")
    (scratch / "variants.json").write_bytes(canonical(variants))


def fixture_policy_and_settings(variants):
    policy = json.loads((ROOT / "configs/evidence/owner-beta-daily-price-policy-v1.json").read_bytes())
    pins = variants["baseline"]["pins"]
    policy["base"]["pins"] = {key: pins[key] for key in policy["base"]["pins"]}
    policy_bytes = canonical(policy)
    settings = {
        "schema": "owner-beta-daily-process-v1", "owner": OWNER,
        "policy_sha256": digest(policy_bytes),
        "code_commit": variants["baseline"]["commit"],
        "entitlement_reference": ENTITLEMENT, "entitlement_sha256": digest(ENTITLEMENT.encode()),
        "first_auto_session": FIRST.isoformat(),
    }
    return policy_bytes, settings


class DisposableDatabase:
    def __init__(self, project):
        self.compose = ["docker", "compose", "--project-name", project, "-f", str(ROOT / "deploy/qa/qa-db.compose.yml")]
        self.env = {**os.environ, "LAGRANGE_QA_DB_PORT": str(DB_PORT)}
        self.seed = "fixture_seed"

    def __enter__(self):
        try:
            subprocess.run([*self.compose, "up", "-d", "--wait"], env=self.env, check=True)
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        subprocess.run([*self.compose, "down", "-v", "--remove-orphans"], env=self.env, check=True)

    def sql(self, statement, database="postgres", *, user="postgres", transactional=False):
        command = [
            *self.compose, "exec", "-T", "-e", "PGPASSWORD=lagrange", "qa-db",
            "psql", "-XwqAt", "-v", "ON_ERROR_STOP=1", "-v", "VERBOSITY=sqlstate",
            "--host", "127.0.0.1", "--username", user, "--dbname", database,
        ]
        if transactional:
            command += ["--single-transaction"]
        result = subprocess.run(
            [*command, "--file", "-"], input=statement.encode(), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env=self.env, timeout=180,
        )
        if result.returncode:
            codes = sorted(set(re.findall(rb"(?:ERROR|FATAL):\s*([A-Z0-9]{5})", result.stderr)))
            raise RuntimeError(f"disposable PostgreSQL command failed, SQLSTATE={codes}")
        return result.stdout.decode().strip()

    def initialize(self, policy_bytes, config):
        fixture = ROOT / "tests/integration/migration-contract"
        self.sql((fixture / "role-bootstrap.sql").read_text())
        self.sql("CREATE DATABASE fixture_seed")
        self.sql((fixture / "bootstrap.sql").read_text(), self.seed)
        # SQLx 0.9 creates this journal before applying any migration. 0065
        # grants worker read access to it even though Daily runs no ledger check.
        self.sql(
            "CREATE TABLE public._sqlx_migrations (version BIGINT PRIMARY KEY, description TEXT NOT NULL,"
            " installed_on TIMESTAMPTZ NOT NULL DEFAULT now(), success BOOLEAN NOT NULL,"
            " checksum BYTEA NOT NULL, execution_time BIGINT NOT NULL);",
            self.seed, user="migration_owner",
        )
        expected = []
        for migration in sorted((ROOT / "migrations").glob("*.up.sql")):
            contents = migration.read_bytes()
            version_text, name = migration.name.removesuffix(".up.sql").split("_", 1)
            version = int(version_text)
            if not re.fullmatch(r"[a-z0-9_]+", name):
                raise RuntimeError(f"unexpected migration name {migration.name}")
            description = name.replace("_", " ")
            checksum = hashlib.sha384(contents).hexdigest()
            expected.append(f"{version}:{checksum}")
            journal = ("INSERT INTO public._sqlx_migrations(version,description,success,checksum,execution_time) "
                       f"VALUES ({version},'{description}',true,decode('{checksum}','hex'),-1);")
            sql = contents.decode()
            try:
                self.sql(sql + "\n" + journal, self.seed, user="migration_owner",
                         transactional=not sql.startswith("-- no-transaction"))
            except RuntimeError as error:
                raise RuntimeError(f"{migration.name}: {error}") from error
        applied = self.sql(
            "SELECT version||':'||encode(checksum,'hex') FROM public._sqlx_migrations"
            " WHERE success ORDER BY version",
            self.seed, user="migration_owner",
        ).splitlines()
        if applied != expected:
            raise RuntimeError("disposable migration ledger mismatch")
        instruments = ",".join(
            f"('{symbol}.KRX','{symbol}','KRX','KRW','SYNTHETIC_FIXTURE','ETF','ACTIVE')"
            for symbol in SYMBOLS
        )
        self.sql(
            f"INSERT INTO public.instruments(id,symbol,venue,currency,name,asset_class,status) VALUES {instruments};"
            f"INSERT INTO public.users(id,issuer,subject,email) VALUES('{OWNER}','https://benchmark.invalid','fixture','fixture@benchmark.invalid');"
            f"INSERT INTO public.user_roles(user_id,role_id,granted_by) VALUES('{OWNER}','owner','{OWNER}');"
            "INSERT INTO public.data_entitlements(contract_reference,contract_document_sha256,status,covered_datasets,"
            "covered_uses,effective_from,effective_until,managed_by) VALUES("
            f"'{ENTITLEMENT}','{config['entitlement_sha256'][7:]}','ACTIVE','[\"krx_eod_bars\"]',"
            f"'[\"recommendation\"]','2016-08-29','2099-12-31','{OWNER}');",
            self.seed,
            transactional=True,
        )
        control = (ROOT / "deploy/db/owner-beta-daily-control.sql").read_text()
        for action in ("prepare", "enable"):
            statement = control
            for key, value in {
                "ACTION": action, "CONFIG_HEX": canonical(config).hex(), "POLICY_HEX": policy_bytes.hex(),
                "COMMIT": config["code_commit"], "CAPACITY": "10", "LEASE": "60", "BACKOFF": "30",
            }.items():
                statement = statement.replace(f"__{key}__", value)
            expected = "DISABLED" if action == "prepare" else "ENABLED"
            if self.sql(statement, self.seed, user="migration_owner") != f"DAILY_CONTROL: {expected}":
                raise RuntimeError("fixture activation failed")

    def seed_due(self):
        # Only fixture construction advances this row directly. Timed daemons
        # exercise the normal SQL/local interval and receipt gates.
        self.sql("UPDATE public.owner_beta_daily_poll_state SET next_poll_at=clock_timestamp() "
                 "WHERE stage='ADMISSION'", self.seed)

    def admissions(self, database):
        return json.loads(self.sql(
            "SELECT coalesce(json_agg(row_to_json(a) ORDER BY range_end),'[]'::json) FROM ("
            "SELECT admission_sha256,parent_admission_sha256,content_sha256,manifest_sha256,"
            "range_start,range_end,session_count,bar_count FROM public.owner_beta_daily_admissions) a;",
            database,
        ))

    def receipts(self, database):
        return json.loads(self.sql(
            "SELECT coalesce(json_agg(row_to_json(r) ORDER BY started_at),'[]'::json) FROM ("
            "SELECT receipt_id, started_at, completed_at, result_code, admission_sha256, source_frontier_sha256 FROM public.owner_beta_daily_poll_receipts "
            "WHERE stage='ADMISSION') r;", database,
        ))


def state_root(path, stage, config):
    uid = USERS[stage]
    directory(path, uid, uid, 0o700)
    write(path / "poll.lock", b"", uid, uid, 0o600)
    write(path / "checkpoint.json", canonical({
        "schema": "owner-beta-daily-checkpoint-v1", "stage": stage.upper(), "owner": OWNER,
        "policy_sha256": config["policy_sha256"], "generation": 0,
        "last_started_unix_millis": None, "pending": None,
    }), uid, uid, 0o600)


class ReplayFixture:
    def __init__(self, root, scratch, count, seed_cpu, *, setup_only):
        self.root = root
        self.seed_cpu = seed_cpu
        self.variants = json.loads((scratch / "variants.json").read_bytes())
        self.sessions = trading_dates(count)
        now = dt.datetime.now(dt.timezone.utc)
        self.eligible = planner["eligible"](now)
        rollover = dt.datetime.combine(self.eligible + dt.timedelta(days=1), dt.time(16, 30), KST)
        cutoff_margin = dt.timedelta(minutes=160 if count > 20 else 60)
        if rollover - now < cutoff_margin:
            raise RuntimeError(f"benchmark requires {cutoff_margin} before the fixture calendar changes")
        self.raw = root / "raw"
        inputs = raw_files(self.sessions, self.eligible)
        directory(self.raw, GROUP, GROUP, 0o750)
        for name, contents in sorted(inputs.items()):
            path = self.raw / name
            cursor = self.raw
            for component in Path(name).parts[:-1]:
                cursor /= component
                if not cursor.exists():
                    directory(cursor, GROUP, GROUP, 0o750)
            write(path, contents, GROUP, GROUP, 0o640)

        self.binaries = {}
        selected = ("candidate",) if setup_only else ("baseline", "candidate")
        for variant in selected:
            path = root / variant
            executable = (scratch / variant).read_bytes()
            if digest(executable) != self.variants[variant].get("binary_sha256"):
                raise RuntimeError(f"release build identity changed for {variant}")
            write(path, executable, 0, GROUP, 0o550)
            self.binaries[variant] = path
        if not setup_only and self.variants["baseline"]["binary_sha256"] == self.variants["candidate"]["binary_sha256"]:
            raise RuntimeError("baseline and candidate executable hashes match")

        for stage, uid in USERS.items():
            destination = root / (stage + "-base")
            shutil.copytree(scratch / "baseline-base", destination)
            for child in [destination, *destination.rglob("*")]:
                os.chown(child, uid, uid)

        self.policy, settings = fixture_policy_and_settings(self.variants)
        policy_path = root / "policy.json"
        write(policy_path, self.policy, 0, GROUP, 0o440)
        self.password_path = root / "admitter-password"
        write(self.password_path, b"lagrange", USERS["admitter"], USERS["admitter"], 0o400)

        self.config = {
            **settings, "policy_path": str(policy_path),
            "raw_root": str(self.raw), "candidate_root": str(root / "candidates"),
            "admitted_root": str(root / "admitted"), "frontier_root": str(root / "frontiers"),
            "raw_owner_uid": GROUP,
            "scan": {
                "max_manifest_bytes": 8_388_608, "max_manifest_records": 128, "max_batches": 128,
                "max_files_per_batch": 128, "max_files": 8192, "max_batch_metadata_bytes": 1_048_576,
                "max_source_file_bytes": 1_048_576, "max_retained_bytes": 67_108_864,
                "max_open_descriptors": 16384, "max_data_root_bytes": 4096,
                "max_data_root_components": 64, "max_metadata_json_depth": 32,
            },
            "max_artifact_entries": 4096, "max_replay_admissions": 64, "max_cycle_seconds": 300,
        }
        for directory_name, stage in (
            ("candidates", "producer"), ("admitted", "admitter"), ("frontiers", "admitter"),
        ):
            directory(root / directory_name, USERS[stage], GROUP, 0o750)

    def command(self, variant, stage, name, database, cpu, *, once):
        uid = USERS[stage]
        run_root = self.root / name
        directory(run_root, 0, GROUP, 0o750)
        state_paths = {}
        for worker in USERS:
            path = run_root / (worker + "-state")
            if not path.exists():
                state_root(path, worker, self.config)
            state_paths[worker + "_state_root"] = str(path)
        config = {
            **self.config, **state_paths,
            "historical_root": str(self.root / (stage + "-base")),
        }
        path = run_root / (stage + "-config.json")
        config_bytes = canonical(config)
        if not path.exists():
            write(path, config_bytes, 0, GROUP, 0o440)
        elif path.read_bytes() != config_bytes:
            raise RuntimeError("runner config changed between fixture restarts")
        health = run_root / (stage + "-health")
        directory(health, uid, uid, 0o700)
        environment = {
            "APP_ENV": "production", "PRICE_BETA_DAILY_MODE": "owner_only",
            "PRICE_BETA_DAILY_CONFIG_FILE": str(path),
            "PRICE_BETA_DAILY_CONFIG_SHA256": digest(config_bytes),
            "PRICE_BETA_HEALTH_STATE_PATH": str(health / "state.json"),
        }
        if stage == "admitter":
            environment.update({
                "DB_HOST": "127.0.0.1", "DB_PORT": str(DB_PORT), "DB_NAME": database,
                "DB_USER": "daily_input_admitter", "DB_PASSWORD_FILE": str(self.password_path),
            })
        return (
            ["taskset", "-c", str(cpu), "setpriv", f"--reuid={uid}", f"--regid={uid}", f"--groups={GROUP}",
             str(self.binaries[variant]), f"daily-{stage}", *(["--once"] if once else [])],
            environment,
        )

    def once(self, stage, name, database, expected):
        argv, environment = self.command("candidate", stage, name, database, self.seed_cpu, once=True)
        result = subprocess.run(argv, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=330)
        values = [json.loads(line) for line in result.stderr.splitlines()]
        outcomes = [value.get("outcome", value.get("code")) for value in values
                    if value.get("event") != "daily_replay_benchmark_cycle"]
        if result.returncode or outcomes != [expected]:
            raise RuntimeError(f"fixture step {name} {stage} expected {expected} ({result.returncode}, {outcomes})")

    def seed(self, database, *, count=None):
        database.initialize(self.policy, self.config)
        sessions = self.sessions[:count]
        for index, day in enumerate(sessions, start=1):
            name = f"seed-{index}"
            database.seed_due()
            self.once("producer", name, database.seed, "CANDIDATE_READY")
            self.once("admitter", name, database.seed, "ADMITTED")
            print(f"DAILY_REPLAY_FIXTURE_SESSION {index} {day} ADMITTED", flush=True)
        return self.verify_admissions(database.admissions(database.seed), sessions)

    @staticmethod
    def verify_admissions(rows, sessions):
        if len(rows) != len(sessions):
            raise RuntimeError("missing synthetic admissions")
        for index, (row, day) in enumerate(zip(rows, sessions), start=1):
            expected_parent = rows[index - 2]["admission_sha256"] if index > 1 else None
            if (row["range_end"], row["parent_admission_sha256"], row["session_count"], row["bar_count"]) != (
                day.isoformat(), expected_parent, 2452 + index, 11 * (2452 + index),
            ):
                raise RuntimeError("incorrect synthetic admission lineage")
        return rows

    def fingerprints(self):
        return {name: digest_tree(self.root / name) for name in (
            "raw", "producer-base", "admitter-base", "candidates", "admitted", "frontiers",
        )}


def output_event(line):
    event = json.loads(line)
    if event.get("event") not in ("daily_replay_benchmark_cycle", "daily_replay_benchmark_pause", "owner_beta_daily_cycle"):
        raise RuntimeError(f"unexpected benchmark event {event.get('event')!r} {event.get('code')!r}")
    return event


@dataclass(frozen=True)
class Daemon:
    variant: str
    stage: str
    state: str
    database: str
    cpu: int
    outcomes: tuple[str, ...]


REPLAY_PHASE_PREFIX = ("state_context", "historical_base", "catalog", "sealed_chain", "raw_capture")
PRODUCER_REPLAY_PHASES = {
    "baseline": REPLAY_PHASE_PREFIX + ("source_refresh", "calendar", "next_session", "decision"),
    "candidate": REPLAY_PHASE_PREFIX + ("calendar", "next_session", "source_refresh", "decision"),
}
ADMITTER_REPLAY_PREFIX = REPLAY_PHASE_PREFIX + ("source_refresh", "calendar", "calendar_sql", "decision", "receipt_sql")


def replay_phases(variant, stage, receipt_phases):
    if stage == "producer":
        return PRODUCER_REPLAY_PHASES[variant]
    return (*ADMITTER_REPLAY_PREFIX, *receipt_phases, "finish")


def verify_replay_phases(variant, stage, sample, receipt_phases):
    order = tuple(phase["stage"] for phase in sample["phases"])
    if order != replay_phases(variant, stage, receipt_phases) or any(
        sum(phase[clock] for phase in sample["phases"]) != sample[clock]
        for clock in ("cpu_ns", "wall_ns")
    ):
        raise RuntimeError(f"{variant} {stage} replay trace does not match its instrumented executable: {order}")


def collect_daemons(fixture, daemons, *, after_cycles=None, on_receipt_pause=None):
    """Observe live daemons on different CPUs during the same time window."""
    actions = dict(after_cycles or {})
    processes = {}
    pending = {}
    buffers = {}
    samples_by_daemon = {name: [] for name in daemons}
    max_rss_kib = {}
    end = time.monotonic() + max(len(daemon.outcomes) for daemon in daemons.values()) * 360
    with selectors.DefaultSelector() as selector:
        try:
            for name, daemon in daemons.items():
                argv, environment = fixture.command(
                    daemon.variant, daemon.stage, daemon.state, daemon.database, daemon.cpu, once=False)

                if on_receipt_pause:
                    environment["DAILY_REPLAY_BENCHMARK_PAUSE_RECEIPT"] = "2"
                process = subprocess.Popen(
                    argv, env=environment, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL,
                    stdin=subprocess.PIPE if on_receipt_pause else subprocess.DEVNULL,
                )
                processes[name] = process
                buffers[name] = b""
                selector.register(process.stderr, selectors.EVENT_READ, name)
            while selector.get_map():
                remaining = end - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError("benchmark daemon deadline exceeded")
                for key, _ in selector.select(min(remaining, 10)):
                    name = key.data
                    daemon = daemons[name]
                    data = os.read(key.fd, 65536)
                    if not data:
                        raise RuntimeError(f"{daemon.variant} {daemon.stage} daemon exited before completing samples")
                    chunks = (buffers[name] + data).split(b"\n")
                    buffers[name] = chunks.pop()
                    for line in chunks:
                        event = output_event(line)
                        if event["event"] == "daily_replay_benchmark_pause":
                            if not on_receipt_pause or event["stage"] != "receipt_sql":
                                raise RuntimeError("unexpected receipt synchronization point")
                            on_receipt_pause()
                            on_receipt_pause = None
                            processes[name].stdin.write(b"1")
                            processes[name].stdin.flush()
                            continue
                        if event["event"] == "daily_replay_benchmark_cycle":
                            if name in pending:
                                raise RuntimeError("cycle elapsed without an outcome")
                            pending[name] = event
                            continue
                        collected = samples_by_daemon[name]
                        expected = daemon.outcomes[len(collected)]
                        outcome = event.get("outcome", event.get("code"))
                        if outcome != expected or name not in pending:
                            raise RuntimeError(f"{daemon.variant} {daemon.stage} expected {expected}: {event}")
                        sample = pending.pop(name)
                        if outcome == "REPLAY":
                            verify_replay_phases(
                                daemon.variant, daemon.stage, sample,
                                fixture.variants[daemon.variant]["receipt_phases"],
                            )
                        if collected:
                            interval = sample["completed_ns"] - collected[-1]["completed_ns"]
                            if interval < 60_000_000_000 or interval < sample["wall_ns"]:
                                raise RuntimeError("daemon replay interval did not include its normal pause")
                            sample["completion_interval_ns"] = interval
                        collected.append(sample)
                        print(json.dumps({
                            **sample, "variant": daemon.variant, "stage": daemon.stage,
                            "outcome": outcome, "sample": len(collected), "cpu_affinity": daemon.cpu,
                        }, sort_keys=True), flush=True)
                        checkpoint = len(collected)
                        if checkpoint in actions and all(
                            len(samples) == checkpoint for samples in samples_by_daemon.values()
                        ):
                            actions.pop(checkpoint)()
                        if len(collected) == len(daemon.outcomes):
                            selector.unregister(key.fileobj)
                            process = processes[name]
                            status = Path(f"/proc/{process.pid}/status").read_text()
                            match = re.search(r"^VmHWM:\s+(\d+) kB$", status, re.MULTILINE)
                            max_rss_kib[name] = int(match[1]) if match else None
                            process.send_signal(signal.SIGTERM)
                            break
        finally:
            for process in processes.values():
                if process.stdin:
                    process.stdin.close()
                if process.poll() is None:
                    process.send_signal(signal.SIGTERM)
            forced_stop = False
            for process in processes.values():
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                    forced_stop = True
                finally:
                    process.stderr.close()
            if forced_stop:
                raise RuntimeError("benchmark daemon failed to shut down")
    if actions or on_receipt_pause:
        raise RuntimeError("daemon synchronization point was not reached")
    if any(process.returncode for process in processes.values()):
        raise RuntimeError("benchmark daemon returned an error at shutdown")
    return samples_by_daemon, max_rss_kib


def summary(values):
    return {"median": statistics.median(values), "min": min(values), "max": max(values)}


def summarize(samples_by_variant):
    report = {}
    for variant, samples in samples_by_variant.items():
        cold, *steady = samples
        measures = ("cpu_ns", "wall_ns", "completion_interval_ns")
        phases = tuple(phase["stage"] for phase in cold["phases"])
        report[variant] = {
            "cold_cycle": cold,
            "steady": {measure: summary([sample[measure] for sample in steady]) for measure in measures},
            "phases": {
                phase: {
                    clock: summary([value[clock] for sample in steady for value in sample["phases"]
                                    if value["stage"] == phase])
                    for clock in ("cpu_ns", "wall_ns")
                }
                for phase in sorted(phases)
            },
        }
        if "receipt_guard" in phases:
            guard_phases = {"receipt_guard", "receipt_custody"}
            through_commit = {*guard_phases, "receipt_commit"}
            report[variant]["receipt_post_reply_wall_ns"] = {
                "before_commit": summary([
                    sum(phase["wall_ns"] for phase in sample["phases"] if phase["stage"] in guard_phases)
                    for sample in steady
                ]),
                "through_commit_return": summary([
                    sum(phase["wall_ns"] for phase in sample["phases"] if phase["stage"] in through_commit)
                    for sample in steady
                ]),
            }
    return report


def append_conflicting_bar(raw, session):
    control = raw / "manifests/provider=kis/market=kr"
    manifest = control / "manifest.jsonl"
    lock = control / "commit.lock"
    batch_id = str(uuid.uuid5(uuid.UUID(OWNER), f"kis:{session}"))
    new_batch_id = str(uuid.uuid5(uuid.UUID(OWNER), f"correction:{session}"))
    parent = raw / f"provider=kis/market=kr/date={session}"
    old_batch = parent / f"batch={batch_id}"
    record = json.loads((old_batch / "batch.json").read_bytes())
    entry = next(file for file in record["files"] if file["kind"] == "bars")
    row = json.loads((old_batch / entry["file_name"]).read_bytes())
    row["output2"][0]["stck_clpr"] = "95"
    row["output2"][0]["acml_tr_pbmn"] = "19000"
    contents = canonical(row)
    entry.update(content_hash=digest(contents), size_bytes=len(contents))
    record.update(
        batch_id=new_batch_id, files=[entry],
        retrieved_at=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
    )
    with lock.open("rb") as locked:
        fcntl.flock(locked, fcntl.LOCK_EX)
        new_batch = parent / f"batch={new_batch_id}"
        directory(new_batch, GROUP, GROUP, 0o750)
        write(new_batch / entry["file_name"], contents, GROUP, GROUP, 0o640)
        write(new_batch / "batch.json", canonical(record), GROUP, GROUP, 0o640)
        with manifest.open("ab") as stream:
            stream.write(canonical(record) + b"\n")
            stream.flush()
            os.fsync(stream.fileno())


def verify_warm_correction(fixture, database, cpus, admitted):
    """Start fresh daemons and check a conflicting append after their first replay."""
    name = "fixture_correction"
    database.sql(f"CREATE DATABASE {name} TEMPLATE fixture_seed")
    daemons = {
        stage: Daemon("candidate", stage, "correction-run", name, cpu, ("REPLAY", outcome))
        for (stage, outcome), cpu in zip(
            (("producer", "CONFLICT"), ("admitter", "BLOCKED")), cpus, strict=True
        )
    }
    collect_daemons(
        fixture, daemons, after_cycles={1: lambda: append_conflicting_bar(fixture.raw, fixture.sessions[-1])}
    )
    if database.admissions(name) != admitted:
        raise RuntimeError("warm correction changed the previously admitted inputs")
    last = database.receipts(name)[-1]
    events = database.sql(
        "SELECT source_kind||':'||code FROM public.owner_beta_daily_source_events", name
    ).splitlines()
    if last["result_code"] != "INPUT_BLOCKED" or events != ["BAR:SEALED_SOURCE_CHANGED"]:
        raise RuntimeError(f"warm correction did not produce the expected blocked evidence: {events}")
    return {"producer": "CONFLICT", "admitter": last["result_code"], "source_events": events}


def verify_next_session(fixture, database, cpu):
    if len(fixture.sessions) != 2:
        raise RuntimeError("the new-session setup check requires a two-session fixture")
    first = fixture.seed(database, count=1)
    database.seed_due()
    daemon = Daemon(
        "candidate", "admitter", "new-session-admitter", database.seed, cpu,
        ("REPLAY", "ADMITTED", "REPLAY", "CONFIGURATION"),
    )
    policy_path = fixture.root / "policy.json"
    modified_policy = fixture.policy.replace(b'"vendor_snapshot":true', b'"vendor_snapshot":null', 1)
    if modified_policy == fixture.policy or len(modified_policy) != len(fixture.policy):
        raise RuntimeError("the synthetic policy mutation must preserve file length")
    try:
        collect_daemons(
            fixture, {"admitter": daemon},
            after_cycles={
                1: lambda: fixture.once("producer", "new-session-producer", database.seed, "CANDIDATE_READY"),
                3: lambda: policy_path.write_bytes(modified_policy),
            },
        )
    finally:
        policy_path.write_bytes(fixture.policy)
    rows = fixture.verify_admissions(database.admissions(database.seed), fixture.sessions)
    receipts = database.receipts(database.seed)
    old_tip, new_tip = first[0]["admission_sha256"], rows[-1]["admission_sha256"]
    expected_pins = [old_tip, old_tip, new_tip, new_tip]
    if rows[:1] != first or [receipt["admission_sha256"] for receipt in receipts] != expected_pins:
        raise RuntimeError("warm Admitter did not independently register the next session")
    if [receipt["result_code"] for receipt in receipts] != ["VERIFIED"] * 4:
        raise RuntimeError("changed policy unexpectedly reached the SQL receipt gate")
    print("DAILY_REPLAY_BENCHMARK_NEW_SESSION_AND_POLICY_CHANGE_PASSED", flush=True)
    return rows


def verify_midcycle_revalidation(fixture, database, cpu, admitted, *, case, target, modified, expected):
    name = f"fixture_midcycle_{case}"
    database.sql(f"CREATE DATABASE {name} TEMPLATE fixture_seed")
    original = target.read_bytes()
    if len(original) != len(modified) or original == modified:
        raise RuntimeError("the synthetic mid-cycle mutation must preserve file length")

    def replace(contents):
        with target.open("r+b") as file:
            file.write(contents)
            file.flush()
            os.fsync(file.fileno())

    old_receipts = database.receipts(name)
    old_receipt_count = len(old_receipts)
    daemon = Daemon("candidate", "admitter", name, name, cpu, ("REPLAY", expected))
    try:
        measured, _ = collect_daemons(fixture, {"admitter": daemon}, on_receipt_pause=lambda: replace(modified))
    finally:
        replace(original)
    after_mutation = database.receipts(name)
    receipts = after_mutation[old_receipt_count:]
    if (after_mutation[:old_receipt_count] != old_receipts
            or len(receipts) != 2 or [receipt["result_code"] for receipt in receipts] != ["VERIFIED", None]
            or database.admissions(name) != admitted):
        raise RuntimeError(f"mid-cycle {case} mutation did not leave the new receipt unverified")
    start = measured["admitter"][-1]["completed_ns"] - measured["admitter"][-1]["wall_ns"]
    # Wait out both existing minute gates and reuse the exact checkpoint so
    # restart must handle the earlier unverified receipt.
    earliest_restart = dt.datetime.fromisoformat(receipts[-1]["started_at"]) + dt.timedelta(seconds=61)
    time.sleep(max(
        0, 61 - (time.monotonic_ns() - start) / 1_000_000_000,
        (earliest_restart - dt.datetime.now(dt.timezone.utc)).total_seconds(),
    ))
    restart = Daemon("candidate", "admitter", name, name, cpu, ("REPLAY",))
    collect_daemons(fixture, {"admitter": restart})
    after_restart = database.receipts(name)
    if (len(after_restart) != len(after_mutation) + 1 or after_restart[:-1] != after_mutation
            or after_restart[-1]["result_code"] != "VERIFIED"
            or after_restart[-1]["admission_sha256"] != admitted[-1]["admission_sha256"]
            or database.admissions(name) != admitted):
        raise RuntimeError("restarted Admitter did not independently revalidate the restored inputs")
    return {"midcycle_outcome": expected, "midcycle_receipt": "STARTED", "restart": "REPLAY"}


def verify_replay_invalidation(fixture, database, cpus, admitted):
    session = fixture.sessions[-1]
    batch_id = uuid.uuid5(uuid.UUID(OWNER), f"kis:{session}")
    raw = fixture.raw / f"provider=kis/market=kr/date={session}/batch={batch_id}/bar-{SYMBOLS[0]}.json"
    bar = json.loads(raw.read_bytes())
    bar["output2"][0]["stck_clpr"] = str(int(bar["output2"][0]["stck_clpr"]) + 1)
    raw_guard = verify_midcycle_revalidation(
        fixture, database, cpus[0], admitted, case="raw_body", target=raw,
        modified=canonical(bar), expected="INPUT_BLOCKED",
    )

    if len(admitted) < 2:
        raise RuntimeError("ancestor mutation requires a non-tip admission")
    digest_name = admitted[0]["admission_sha256"].removeprefix("sha256:")
    ancestor = fixture.root / "admitted" / digest_name / "bars.ndjson"
    original = ancestor.read_bytes()
    if not original.startswith(b"{"):
        raise RuntimeError("synthetic ancestor bars is not a row stream")
    ancestor_guard = verify_midcycle_revalidation(
        fixture, database, cpus[0], admitted, case="ancestor_bars", target=ancestor,
        modified=b"[" + original[1:], expected="INVALID_ARTIFACT",
    )
    return {
        "raw_body": raw_guard, "ancestor_bars": ancestor_guard,
        "warm_correction": verify_warm_correction(fixture, database, cpus, admitted),
    }


def require_hosted_root():
    if os.geteuid() != 0 or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        raise RuntimeError("the runtime fixture requires an isolated GitHub-hosted job")
    os.umask(0o077)


def preflight(scratch):
    require_hosted_root()
    variants = json.loads((scratch / "variants.json").read_bytes())
    policy, settings = fixture_policy_and_settings(variants)
    project = "lagrange-replay-preflight-" + uuid.uuid4().hex[:8]
    with DisposableDatabase(project) as database:
        database.initialize(policy, settings)
        if database.admissions(database.seed) or database.receipts(database.seed):
            raise RuntimeError("preflight found existing admissions or poll receipts")
    print("DAILY_REPLAY_BENCHMARK_PREFLIGHT_PASSED", flush=True)


def benchmark(scratch, count, output, *, setup_only=False):
    require_hosted_root()
    resource.setrlimit(resource.RLIMIT_NOFILE, (32768, resource.getrlimit(resource.RLIMIT_NOFILE)[1]))
    cpus = sorted(os.sched_getaffinity(0))[:2]
    if len(cpus) != 2:
        raise RuntimeError("benchmark requires two available logical CPUs")
    with tempfile.TemporaryDirectory(prefix="lagrange-replay-benchmark-", dir="/var/lib") as root:
        root = Path(root)
        directory(root, 0, GROUP, 0o750)
        fixture = ReplayFixture(root, scratch, count, cpus[0], setup_only=setup_only)
        with DisposableDatabase(root.name.lower()) as database:
            if setup_only:
                admitted = verify_next_session(fixture, database, cpus[0])
                database.seed_due()
                invalidation = verify_replay_invalidation(fixture, database, cpus, admitted)
                print(json.dumps(invalidation, sort_keys=True), flush=True)
                return
            admitted = fixture.seed(database)
            database.seed_due()
            seed_receipts = database.receipts(database.seed)
            databases = {variant: f"fixture_{variant}" for variant in fixture.variants}
            for name in databases.values():
                database.sql(f"CREATE DATABASE {name} TEMPLATE fixture_seed")
            before = fixture.fingerprints()
            stages = {}
            for stage, affinities in (("producer", cpus), ("admitter", list(reversed(cpus)))):
                daemons = {
                    variant: Daemon(variant, stage, variant + "-run", db, cpu, ("REPLAY",) * (SAMPLES + 1))
                    for (variant, db), cpu in zip(databases.items(), affinities, strict=True)
                }
                measured, rss = collect_daemons(fixture, daemons)
                stages[stage] = {"samples": measured, "summary": summarize(measured), "peak_rss_kib": rss}
            for variant, name in databases.items():
                receipts = database.receipts(name)
                if receipts[:len(seed_receipts)] != seed_receipts or database.admissions(name) != admitted:
                    raise RuntimeError("replay changed an existing receipt or admission")
                fresh = receipts[len(seed_receipts):]
                if len(fresh) != SAMPLES + 1 or len({r["receipt_id"] for r in fresh}) != len(fresh) or any(
                    r["result_code"] != "VERIFIED" or r["completed_at"] is None
                    or r["admission_sha256"] != admitted[-1]["admission_sha256"]
                    or r["source_frontier_sha256"] != seed_receipts[-1]["source_frontier_sha256"]
                    for r in fresh
                ):
                    raise RuntimeError("replay did not produce the expected new verified receipts")
                completed = [dt.datetime.fromisoformat(receipt["completed_at"]) for receipt in fresh]
                receipt_gaps = [(later - earlier).total_seconds()
                                for earlier, later in zip(completed, completed[1:])]
                if variant == "candidate" and any(not 0 < gap <= 180 for gap in receipt_gaps):
                    raise RuntimeError(f"candidate receipt intervals fall outside the 180-second freshness window: {receipt_gaps}")
                stages["admitter"][variant + "_verified_receipts"] = {
                    "count": len(fresh), "completed_at_interval_seconds": summary(receipt_gaps),
                    "completed_at_intervals_seconds": receipt_gaps,
                }
            if fixture.fingerprints() != before:
                raise RuntimeError("replay changed protected source or artifact bytes")
            report = {
                "variants": fixture.variants, "sessions": count,
                "session_range": [fixture.sessions[0].isoformat(), fixture.sessions[-1].isoformat()],
                "admission_tip_sha256": admitted[-1]["admission_sha256"],
                "source_frontier_tip_sha256": seed_receipts[-1]["source_frontier_sha256"],
                "manifest_bytes": sum(path.stat().st_size for path in (root / "admitted").glob("*/manifest.json")),
                "inputs": before, "stages": stages,
                "invalidation": verify_replay_invalidation(fixture, database, cpus, admitted),
            }
            with output.open("xb") as file:
                file.write(json.dumps(report, indent=2, sort_keys=True).encode() + b"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    preparation = subcommands.add_parser("prepare")
    preparation.add_argument("scratch", type=Path)
    preparation.add_argument("--candidate", type=candidate_commit, metavar="COMMIT_SHA", help="defaults to HEAD")
    subcommands.add_parser("preflight").add_argument("scratch", type=Path)
    compile_step = subcommands.add_parser("compile")
    compile_step.add_argument("scratch", type=Path)
    compile_step.add_argument("--candidate-only", action="store_true", help="build only for reduced setup verification")
    runtime = subcommands.add_parser("measure")
    runtime.add_argument("scratch", type=Path)
    runtime.add_argument("output", type=Path)
    runtime.add_argument("--setup-only", action="store_true")
    runtime.add_argument("--sessions", type=int, choices=range(2, 59), default=20, metavar="2..58")
    args = parser.parse_args()
    scratch = args.scratch.resolve(strict=True)
    if args.command == "prepare":
        prepare(scratch, args.candidate)
    elif args.command == "preflight":
        preflight(scratch)
    elif args.command == "compile":
        compile_binaries(scratch, candidate_only=args.candidate_only)
    else:
        benchmark(scratch, args.sessions, args.output.resolve(), setup_only=args.setup_only)


if __name__ == "__main__":
    main()

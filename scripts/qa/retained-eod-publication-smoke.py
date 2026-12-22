#!/usr/bin/env python3
"""Run the retained publisher in the disposable, migrated research smoke project."""

import argparse
import contextlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import retained_eod_smoke_fixture as fixture


ROOT = fixture.ROOT
COMPOSE = ROOT / "deploy/compose/compose.yml"
OVERLAY = ROOT / "deploy/compose/compose.retained-eod-publication.yml"
SERVICE = "research-retained-eod-publisher"
PROFILE = "retained-eod-publisher"
NETWORK = "research-publication-db"
DATABASE = "retained_eod_smoke"
PROJECT_LABEL = "com.docker.compose.project"

DB_SNAPSHOT = """
SET TIME ZONE 'UTC';
SELECT jsonb_build_object(
    'batches', COALESCE((
        SELECT jsonb_agg(to_jsonb(b) ORDER BY source_file_name, source_batch_id, id)
        FROM data_batches b
        WHERE provider = 'KRX' AND market = 'KR'
    ), '[]'::jsonb),
    'history', COALESCE((
        SELECT jsonb_agg(to_jsonb(v) ORDER BY session_date, source_version)
        FROM trading_calendar_versions v
        WHERE exchange = 'KRX'
    ), '[]'::jsonb),
    'projection', COALESCE((
        SELECT jsonb_agg(to_jsonb(c) ORDER BY session_date)
        FROM trading_calendars c
        WHERE exchange = 'KRX'
    ), '[]'::jsonb)
);
"""

SEED_ENTITLEMENT = """
INSERT INTO data_entitlements (
    contract_document_sha256, contract_reference, status, covered_datasets,
    covered_uses, effective_from, effective_until, managed_by
) VALUES (
    repeat('d', 64), :'entitlement', 'ACTIVE', '["krx_eod_bars"]'::jsonb,
    '["dataset"]'::jsonb, DATE '2026-09-01', DATE '2026-09-30',
    '00000000-0000-4000-8000-000000000042'::uuid
);
"""


def run(step, command, env=None, stdin=None, timeout=120):
    try:
        result = subprocess.run(command, input=stdin, capture_output=True, env=env,
                                cwd=ROOT, check=False, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{step} timed out") from None
    fixture.require(result.returncode == 0, f"{step} exited {result.returncode}")
    return result.stdout


def docker(step, *args, **kwargs):
    return run(step, ["docker", *args], **kwargs)


def compose(project, env, *args, opt_in=False, **kwargs):
    options = ["compose", "--env-file", "/dev/null", "-p", project, "-f", str(COMPOSE)]
    if opt_in:
        options += ["-f", str(OVERLAY), "--profile", PROFILE]
    return docker("Compose " + args[0], *options, *args, env=env, **kwargs)


def inspect(kind, name):
    entry, = json.loads(docker(f"inspect {kind}", kind, "inspect", name))
    return entry


def psql(project, env, database, sql, *variables):
    result = compose(project, env, "exec", "-T", "postgres", "psql", "-X", "-qAt",
                     "-v", "ON_ERROR_STOP=1", "-U", "lagrange", "-d", database,
                     *variables, stdin=sql.encode("utf-8"))
    return result.decode("utf-8").strip()


def database_snapshot(project, env):
    return json.loads(psql(project, env, DATABASE, DB_SNAPSHOT))


def raw_snapshot(data, image):
    return fixture.read_archive(docker(
        "read-only Raw audit", "run", "--rm", "--pull", "never", "--network", "none",
        "--read-only", "--user", "10001:10001", "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true",
        "--mount", f"type=bind,src={data / 'raw'},dst=/data/raw,readonly",
        "--entrypoint", "/bin/sh", image, "-ec", "tar -C /data/raw -cf - .",
    ))


def check_postgres(project, env, opt_in):
    container = compose(project, env, "ps", "-q", "postgres", opt_in=opt_in).decode().strip()
    db = inspect("container", container)
    labels = db["Config"]["Labels"]
    fixture.require(labels.get(PROJECT_LABEL) == project and
                    labels.get("com.docker.compose.service") == "postgres" and
                    db["State"]["Health"]["Status"] == "healthy", "smoke PostgreSQL identity differs")
    fixture.require(any(mount["Type"] == "volume" and
                        mount["Name"] == env["LAGRANGE_PGDATA_VOLUME"] and
                        mount["Destination"] == "/var/lib/postgresql"
                        for mount in db["Mounts"]), "smoke PostgreSQL volume differs")
    networks = set(db["NetworkSettings"]["Networks"])
    fixture.require((f"{project}_{NETWORK}" in networks) == opt_in,
                    "smoke PostgreSQL overlay attachment differs")
    return db["Id"]


def check_network(project, db_id):
    network = inspect("network", f"{project}_{NETWORK}")
    fixture.require(network["Labels"].get(PROJECT_LABEL) == project and network["Internal"]
                    and set(network["Containers"]) == {db_id},
                    "publisher network is not internal with only the disposable PostgreSQL peer")


def check_publisher(project, scratch, env, image_id, container):
    record = inspect("container", container)
    config = record["Config"]
    expected_env = {"APP_ENV": "production", "RESEARCH_FETCH_MODE": "credentialed",
                    "RESEARCH_ENTITLEMENT_REFERENCE": fixture.ENTITLEMENT,
                    "RESEARCH_RAW_ROOT": "/data", "RESEARCH_CANDIDATE_ENABLED": "false",
                    "LAGRANGE_CODE_COMMIT": env["LAGRANGE_CODE_COMMIT"],
                    "DB_HOST": "postgres", "DB_PORT": "5432",
                    "DB_NAME": DATABASE, "DB_USER": "research_writer",
                    "DB_PASSWORD_FILE": "/run/secrets/db_research_password"}
    configured = dict(value.split("=", 1) for value in config["Env"])
    labels = config["Labels"]
    fixture.require(record["Image"] == image_id and config["User"] == "10001:10001"
                    and config["Entrypoint"] == ["/usr/local/bin/research-worker"]
                    and config["Cmd"] == ["--publish-retained-eod", "--date", fixture.TARGET]
                    and record["HostConfig"]["ReadonlyRootfs"]
                    and labels.get(PROJECT_LABEL) == project
                    and labels.get("com.docker.compose.service") == SERVICE,
                    "publisher image, runtime identity, or command differs")
    fixture.require(all(configured.get(key) == value for key, value in expected_env.items())
                    and not any(key.startswith("KIS_") for key in configured),
                    "publisher credential binding or provider isolation differs")
    fixture.require(set(record["NetworkSettings"]["Networks"]) == {f"{project}_{NETWORK}"},
                    "publisher joined a network outside the internal database network")

    raw = scratch / "raw"
    expected_mounts = {"/data/raw": (str(raw), False)}
    for provider in ("kis-normalized", "kis-calendar-normalized"):
        for relative in (f"provider={provider}", f"manifests/provider={provider}"):
            expected_mounts[f"/data/raw/{relative}"] = (str(raw / relative), True)
    expected_mounts["/run/secrets/db_research_password"] = (
        str(Path(env["LAGRANGE_RUNTIME_SECRET_DIR"]) / "research-worker/db_research_password"),
        False,
    )
    mounts = {item["Destination"]: (item["Source"], item["RW"]) for item in record["Mounts"]
              if item["Type"] == "bind"}
    fixture.require(mounts == expected_mounts
                    and all(item["Type"] == "bind" or
                            (item["Type"] == "tmpfs" and item["Destination"] == "/tmp")
                            for item in record["Mounts"]),
                    "publisher mount set or Raw write scope differs")


def publish(project, scratch, env, image_id, outcome):
    container = f"{project}-retained-eod-{outcome}"
    existing = docker("check publisher name", "ps", "-aq", "--filter", f"name=^/{container}$")
    fixture.require(not existing.strip(), "publisher container name is already in use")
    run_env = dict(env, POSTGRES_DB=DATABASE)
    try:
        stdout = compose(
            project, run_env, "run", "--no-deps", "--pull", "never", "-T",
            "--name", container, SERVICE, "--publish-retained-eod", "--date", fixture.TARGET,
            opt_in=True,
        )
        record = json.loads(stdout)
        expected = {"status": "ok", "phase": "publication", "outcome": outcome,
                    "date": fixture.TARGET, "batch_id": fixture.EOD_ID, "db": True,
                    "publication": True, "curated": False, "reused_existing_source": True}
        fixture.require(all(record.get(key) == value for key, value in expected.items()),
                        f"publisher outcome differs from {outcome}")
        check_publisher(project, scratch, run_env, image_id, container)
    finally:
        owned = docker("find smoke publisher", "ps", "-aq",
                       "--filter", f"name=^/{container}$", "--filter", f"label={PROJECT_LABEL}={project}",
                       "--filter", f"label=com.docker.compose.service={SERVICE}").decode().split()
        if owned:
            docker("remove smoke publisher", "rm", "-f", *owned)


def restore_postgres(project, env):
    compose(project, env, "up", "-d", "--no-deps", "--pull", "never", "--wait",
            "--wait-timeout", "90", "postgres")
    check_postgres(project, env, opt_in=False)
    network = f"{project}_{NETWORK}"
    existing = docker("find smoke network", "network", "ls", "--filter", f"name=^{network}$",
                      "--filter", f"label={PROJECT_LABEL}={project}", "--format", "{{.Name}}")
    if network in existing.decode().splitlines():
        docker("remove empty publisher network", "network", "rm", network)


def clean_data(project, env, scratch):
    compose(project, env, "run", "--rm", "--no-deps", "--pull", "never",
            "--entrypoint", "/bin/sh", "research-raw-init", "-ec",
            'for path in /data/raw /data/curated; do find "$path" -mindepth 1 -delete; done')
    (scratch / "raw").rmdir()
    (scratch / "curated").rmdir()
    scratch.rmdir()


def exercise(project, temp_root):
    env = os.environ.copy()
    fixture.require(re.fullmatch(r"lagrange-research-smoke-[0-9]+-[0-9]+", project)
                    and temp_root.name.startswith(project + ".")
                    and temp_root.is_absolute() and temp_root.resolve() == temp_root
                    and temp_root.is_dir(), "use the disposable research smoke project and temp root")
    fixture.require(env.get("LAGRANGE_PGDATA_VOLUME") == f"{project}-pgdata"
                    and env.get("LAGRANGE_RUNTIME_SECRET_DIR") == str(temp_root / "runtime-secrets")
                    and env.get("LAGRANGE_DATA_DIR") == str(temp_root / "data")
                    and env.get("POSTGRES_USER") == env.get("POSTGRES_DB") == "lagrange"
                    and re.fullmatch(r"[0-9a-f]{40}", env.get("LAGRANGE_CODE_COMMIT", "")),
                    "research smoke environment does not match the disposable project")
    env.pop("COMPOSE_PROFILES", None)
    checkout = run("read checkout", ["git", "rev-parse", "HEAD"]).decode().strip()
    fixture.require(checkout == env["LAGRANGE_CODE_COMMIT"], "smoke image tag must match the checkout")
    image = f"lagrange-station-research-worker:{checkout}"
    built = inspect("image", image)
    fixture.require(built["Config"]["Labels"]["org.opencontainers.image.revision"] == checkout,
                    "smoke worker image revision differs from checkout")
    image_id = built["Id"]
    check_postgres(project, env, opt_in=False)

    scratch = temp_root / "retained-eod"
    scratch.mkdir(mode=0o700)
    fixture_env = dict(env, LAGRANGE_DATA_DIR=str(scratch),
                       RESEARCH_ENTITLEMENT_REFERENCE=fixture.ENTITLEMENT)
    with contextlib.ExitStack() as cleanup:
        cleanup.callback(shutil.rmtree, scratch)
        fixture.seed(scratch / "raw")
        (scratch / "curated").mkdir()
        cleanup.pop_all()
        cleanup.callback(clean_data, project, fixture_env, scratch)
        compose(project, fixture_env, "run", "--rm", "--no-deps", "--pull", "never", "research-raw-init")
        before = raw_snapshot(scratch, image)
        fixture.audit_wire(before)
        fixture.require(not any(fixture.manifest_path(provider) in before
                                for provider in ("kis-normalized", "kis-calendar-normalized")),
                        "normalized output already exists before cold publication")

        cleanup.callback(restore_postgres, project, env)
        compose(project, fixture_env, "up", "-d", "--no-deps", "--pull", "never", "--wait",
                "--wait-timeout", "90", "postgres", opt_in=True)
        check_network(project, check_postgres(project, fixture_env, opt_in=True))
        psql(project, env, "postgres", f"CREATE DATABASE {DATABASE} TEMPLATE lagrange;")
        cleanup.callback(psql, project, env, "postgres", f"DROP DATABASE {DATABASE} WITH (FORCE);")
        psql(project, env, "postgres", f"REVOKE CONNECT ON DATABASE {DATABASE} FROM PUBLIC;\n"
             f"GRANT CONNECT ON DATABASE {DATABASE} TO research_writer;")
        psql(project, env, DATABASE, SEED_ENTITLEMENT, "-v", f"entitlement={fixture.ENTITLEMENT}")
        fixture.require(database_snapshot(project, env) == {"batches": [], "history": [], "projection": []},
                        "database already contains fixture date publication")
        publish(project, scratch, fixture_env, image_id, "published")
        published_raw = raw_snapshot(scratch, image)
        published_db = database_snapshot(project, env)
        fixture.require(fixture.wire_tree(before) == fixture.wire_tree(published_raw),
                        "cold publication changed wire Raw")
        fixture.audit_publication(published_raw, published_db)

        publish(project, scratch, fixture_env, image_id, "already_published")
        fixture.require(raw_snapshot(scratch, image) == published_raw, "repeat changed Raw")
        fixture.require(database_snapshot(project, env) == published_db, "repeat changed database rows")
    print("RETAINED_EOD_SMOKE: PASS copied calendar, five date rows, preserved earlier gap, stable replay")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-self-test", action="store_true")
    parser.add_argument("--project")
    parser.add_argument("--temp-root", type=Path)
    args = parser.parse_args()
    if args.fixture_self_test:
        fixture.self_test()
        return
    if not args.project or args.temp_root is None:
        parser.error("--project and --temp-root are required")
    try:
        exercise(args.project, args.temp_root)
    except (RuntimeError, OSError, ValueError, KeyError) as error:
        parser.exit(1, f"RETAINED_EOD_SMOKE: {error}\n")


if __name__ == "__main__":
    main()

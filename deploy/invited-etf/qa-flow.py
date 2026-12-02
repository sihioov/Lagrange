"""Drive the candidate API and worker with five ephemeral sessions in hosted workspace-tests."""

import concurrent.futures
from contextlib import closing
from datetime import date, timedelta
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import signal
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid

import psycopg


ROOT = Path(__file__).resolve().parents[2]
PREFIX = "/api/v1/invited-etf"
FIXTURE_DAY = "2026-12-02"


def request(origin, path, session=None, data=None):
    headers = {}
    if session:
        headers["Cookie"] = f"__Host-lagrange_session={session[0]}"
        headers["X-CSRF-Token"] = session[1]
    if data is not None:
        headers["Content-Type"] = "application/json"
        headers["Idempotency-Key"] = str(uuid.uuid4())
    req = urllib.request.Request(origin + path, headers=headers,
                                 data=None if data is None else json.dumps(data).encode())
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, None


def secret_file(directory, name, value):
    path = directory / name
    path.write_text(value)
    path.chmod(0o600)
    return str(path)


def set_seat(operation, slot, member, operator_id):
    sql = (ROOT / "deploy/invited-etf/seat.sql").read_bytes()
    subprocess.run([
        "docker", "compose", "-f", "deploy/qa/qa-db.compose.yml", "exec", "-T", "qa-db",
        "psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-U", "migration_owner", "-d", "lagrange_invited_synthetic",
        "-v", f"operation={operation}", "-v", f"slot={slot}",
        "-v", f"member_id={member}", "-v", f"owner_id={operator_id}"
    ], input=sql, check=True, stdout=subprocess.DEVNULL, cwd=ROOT)


def create_fixture_members():
    # The hosted QA container disappears after this job. OIDC acceptance runs separately.
    owner_subject = str(uuid.uuid4())
    sessions = []
    compose = ["docker", "compose", "-f", "deploy/qa/qa-db.compose.yml"]
    owner_sql = "/tmp/invited-etf-qa-first-owner.sql"
    subprocess.run([*compose, "cp", "deploy/invited-etf/first-owner.sql", f"qa-db:{owner_sql}"],
                   check=True, cwd=ROOT)
    enroll = [*compose, "exec", "-T", "qa-db", "psql", "-X", "-q", "-v", "ON_ERROR_STOP=1",
              "-U", "migration_owner", "-d", "lagrange_invited_synthetic",
              "-v", "issuer=https://qa.example.invalid/", "-f", owner_sql]
    identity = f"{owner_subject}\n{owner_subject}@example.invalid\n"
    subprocess.run(enroll, input=identity, text=True, stdout=subprocess.DEVNULL, check=True, cwd=ROOT)
    repeated = subprocess.run(enroll, input=identity, text=True, capture_output=True, cwd=ROOT)
    assert repeated.returncode and "the trial already has an enrolled identity" in repeated.stderr
    db = {"host": "127.0.0.1", "port": 55438, "dbname": "lagrange_invited_synthetic",
          "user": "postgres", "password": "lagrange"}
    with psycopg.connect(**db) as connection:
        owner, = connection.execute(
            "SELECT u.id FROM users u JOIN user_roles r ON r.user_id = u.id "
            "WHERE u.subject = %s AND r.role_id = 'owner'", (owner_subject,)
        ).fetchone()
        for seat in range(1, 7):
            actor = uuid.uuid4()
            email = f"{actor}@example.invalid"
            connection.execute("INSERT INTO users (id,issuer,subject,email) VALUES (%s,%s,%s,%s)",
                               (actor, "https://qa.example.invalid/", str(actor), email))
            connection.execute("INSERT INTO user_roles (user_id,role_id) VALUES (%s,'member')", (actor,))
            if seat <= 5:
                connection.execute("""
                    INSERT INTO invitations (user_id,email,invite_hash,status,expires_at,role_id,redeemed_by_user_id,redeemed_at)
                    VALUES (%s,%s,%s,'REDEEMED',now()+interval '1 hour','member',%s,now())
                """, (owner, email, secrets.token_hex(32), actor))
            cookie, csrf = secrets.token_urlsafe(32), secrets.token_hex(32)
            connection.execute("""
                INSERT INTO web_sessions (user_id,session_hash,csrf_hash,auth_time,expires_at)
                VALUES (%s,%s,%s,now(),now()+interval '1 hour')
            """, (actor, hashlib.sha256(cookie.encode()).hexdigest(), hashlib.sha256(csrf.encode()).hexdigest()))
            sessions.append((cookie, csrf, actor))
    for slot, session in enumerate(sessions[:5], start=1):
        set_seat("grant", slot, session[2], owner)
    return owner, sessions


def check_browser(api_origin, cookie, publication, result):
    with closing(socket.socket()) as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    origin = f"http://127.0.0.1:{port}"
    web = ROOT / "apps/web"
    if any(web.glob(".env*")):
        raise RuntimeError("The hosted browser checkout requires a clean web environment")
    environment = {
        "PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "NEXT_TELEMETRY_DISABLED": "1",
        "INVITED_ETF_MODE": "synthetic", "API_INTERNAL_URL": api_origin, "CI": "true",
    }
    process = subprocess.Popen([ROOT / "node_modules/.bin/next", "dev", "--hostname",
                                "127.0.0.1", "--port", str(port)], cwd=web, env=environment,
                               start_new_session=True)
    try:
        for _ in range(100):
            if process.poll() is not None:
                raise RuntimeError("Web exited before readiness")
            try:
                with urllib.request.urlopen(origin + "/healthz", timeout=3) as response:
                    if response.status == 200:
                        break
            except urllib.error.URLError:
                pass
            time.sleep(.25)
        else:
            raise RuntimeError("Web readiness timed out")
        subprocess.run(["node", "deploy/invited-etf/qa-browser.mjs"], cwd=ROOT, env={
            **environment, "INVITED_QA_SCREENSHOT": str(Path(os.environ["RUNNER_TEMP"]) / "invited-etf-ko.png"),
        }, input=json.dumps(dict(origin=origin, cookie=cookie, publication=publication, result=result)),
                       text=True, check=True, timeout=120)
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=20)


def run_flow(origin, worker, env, owner, sessions):
    def once():
        subprocess.run(worker, cwd=ROOT, env=env, check=True, timeout=300)

    once()
    assert request(origin, PREFIX + "/today")[0] == 401
    assert request(origin, PREFIX + "/today", sessions[-1])[0] == 403
    members = sessions[:5]
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        def read(session):
            started = time.perf_counter()
            code, body = request(origin, PREFIX + "/today", session)
            assert code == 200 and body["publication"]["as_of"] == FIXTURE_DAY
            return body["publication"], (time.perf_counter() - started) * 1000

        warm = list(pool.map(read, members))
        shared = warm[0][0]
        assert shared["targets"] and all(row[0] == shared for row in warm)
        cached = list(pool.map(read, members * 10))
        p95 = statistics.quantiles([row[1] for row in cached], n=100, method="inclusive")[94]
        print(f"INVITED_ETF warmed HTTP read p95={p95:.1f}ms across five test sessions", flush=True)
        assert p95 <= 500
        submit_path = PREFIX + f"/publications/{shared['id']}/runs"
        baseline = shared["baseline"]
        start = date.fromisoformat(baseline["start_date"]) + timedelta(days=7)
        window = {"start_date": start.isoformat(), "end_date": baseline["end_date"]}

        def submit(session):
            code, run = request(origin, submit_path, session, window)
            assert code in (200, 201, 202)
            return run["id"]

        runs = list(pool.map(submit, members))
        assert len(set(runs)) == 5 and submit(members[0]) == runs[0]
        assert request(origin, submit_path, members[0], {**window, "dataset_version": "other"})[0] == 400
        assert request(origin, PREFIX + "/runs/" + runs[0], members[1])[0] in (403, 404)

    subprocess.run([sys.executable, "-m", "pytest", "-q",
                    "nt/backtest-worker/tests/test_invited_claim_capacity_pg.py"],
                   cwd=ROOT, env={**env, "INVITED_ETF_QA": "1",
                                  "INVITED_ETF_TEST_RUN_IDS": ",".join(runs)}, check=True, timeout=60)
    for _ in range(6):
        once()
        responses = [request(origin, PREFIX + "/runs/" + run, session)
                     for run, session in zip(runs, members, strict=True)]
        assert all(code == 200 and body["status"] != "failed" for code, body in responses)
        if all(body["status"] == "completed" for _, body in responses):
            break
    for _, body in responses:
        result = body["result"]
        assert body["status"] == "completed"
        assert all(result[key] == value for key, value in window.items())
        assert math.isfinite(result["total_return_pct"]) and -100 <= result["max_drawdown_pct"] <= 0
        assert result == responses[0][1]["result"]
    assert request(origin, PREFIX + "/today", members[0])[1]["publication"] == shared
    with psycopg.connect(host="127.0.0.1", port=55438, dbname="lagrange_invited_synthetic",
                         user="worker", password="lagrange") as db:
        timings = db.execute("""
            SELECT EXTRACT(EPOCH FROM started_at - created_at),
                   EXTRACT(EPOCH FROM completed_at - started_at)
            FROM invited_etf_runs WHERE id = ANY(%s::uuid[])
        """, (runs,)).fetchall()
        publications, = db.execute("""
            SELECT count(*) FROM invited_etf_publications
            WHERE as_of = %s AND strategy_version = %s AND dataset_version = %s
        """, (shared["as_of"], shared["strategy_version"], shared["dataset_version"])).fetchone()
        assert publications == 1 and len(timings) == 5
        for wait, compute in timings:
            assert wait >= 0 and compute >= 0
            print(f"INVITED_ETF queue_wait={wait:.3f}s worker_time={compute:.3f}s")
    check_browser(origin, members[0][0], shared, responses[0][1]["result"])
    set_seat("revoke", 1, members[0][2], owner)
    assert request(origin, PREFIX + "/today", members[0])[0] == 403
    assert request(origin, PREFIX + "/runs/" + runs[0], members[0])[0] in (403, 404)
    print("INVITED_ETF real HTTP and worker: one shared publication, five completed private reports", flush=True)


def main():
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("INVITED_ETF_QA") != "1":
        raise SystemExit("This test uses only the hosted disposable QA database")
    owner, sessions = create_fixture_members()
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        password_file = secret_file(tmp, "db", "lagrange")
        with closing(socket.socket()) as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        base = {
            "PATH": os.environ["PATH"], "HOME": str(tmp), "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONPATH": os.pathsep.join(str(ROOT / part) for part in ("nt", "nt/backtest-worker", "nt/custom-data")),
            "INVITED_ETF_MODE": "synthetic", "LAGRANGE_CODE_COMMIT": os.environ["GITHUB_SHA"],
            "DB_NAME": "lagrange_invited_synthetic",
            "DB_HOST": "127.0.0.1", "DB_PORT": "55438", "DB_PASSWORD_FILE": password_file,
        }
        api_env = {
            **base, "APP_ENV": "production", "APP_LISTEN_ADDR": f"127.0.0.1:{port}",
            "DB_USER": "app", "ADMIN_DB_USER": "admin", "AUDIT_DB_USER": "audit_writer",
            "ADMIN_DB_PASSWORD_FILE": password_file, "AUDIT_DB_PASSWORD_FILE": password_file,
            "CURSOR_SECRET_FILE": secret_file(tmp, "cursor", secrets.token_hex(32)),
            "AUTH0_DOMAIN": "qa.example.invalid", "AUTH0_CLIENT_ID": "isolated-ci",
            "AUTH0_CLIENT_SECRET_FILE": secret_file(tmp, "oidc", secrets.token_hex(32)),
            "AUTH0_REDIRECT_URI": "https://qa.example.invalid/auth/callback",
            "ARTIFACT_ROOT": str(tmp),
        }
        api = Path(os.environ["CARGO_TARGET_DIR"]) / "debug/api-server"
        process = subprocess.Popen([api], env=api_env)
        try:
            origin = f"http://127.0.0.1:{port}"
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("API exited before readiness")
                try:
                    if request(origin, "/readyz")[0] == 200:
                        break
                except urllib.error.URLError:
                    pass
                time.sleep(.15)
            else:
                raise RuntimeError("API readiness timed out")
            worker = [sys.executable, "-m", "backtest_worker", "invited-member",
                      "--once", "--as-of", FIXTURE_DAY]
            run_flow(origin, worker, {**base, "DB_USER": "worker"}, owner, sessions)
        finally:
            process.terminate()
            process.wait(timeout=50)


if __name__ == "__main__":
    main()

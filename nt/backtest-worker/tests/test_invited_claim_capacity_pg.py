"""Opt-in hosted PostgreSQL proof of the invited worker's two-slot claim gate."""
from __future__ import annotations

import os
import sys
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

WORKER_ROOT = Path(__file__).resolve().parent.parent
NT_ROOT = WORKER_ROOT.parent
for path in (NT_ROOT, WORKER_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from backtest_worker.member_repository import (
    DATABASE_NAME,
    DATABASE_USER,
    DatabaseConfig,
    MemberRepository,
)


def _explicitly_targeted(config) -> bool:
    return any("test_invited_claim_capacity_pg.py" in str(argument) for argument in config.args)


def test_three_workers_claim_at_most_two_and_recover_an_expired_lease(request):
    if os.environ.get("INVITED_ETF_QA") != "1":
        if _explicitly_targeted(request.config):
            pytest.fail("INVITED_ETF_QA=1 is required for the dedicated hosted PostgreSQL probe")
        pytest.skip("requires the dedicated hosted PostgreSQL QA opt-in")

    assert os.environ.get("INVITED_ETF_MODE") == "synthetic"
    assert os.environ.get("DB_HOST") == "127.0.0.1"
    assert os.environ.get("DB_PORT") == "55438"
    assert os.environ.get("DB_NAME") == DATABASE_NAME
    assert os.environ.get("DB_USER") == DATABASE_USER
    ids_raw = os.environ.get("INVITED_ETF_TEST_RUN_IDS", "")
    run_ids = [uuid.UUID(item.strip()) for item in ids_raw.split(",") if item.strip()]
    assert len(run_ids) == 5 and len(set(run_ids)) == 5

    repository = MemberRepository(DatabaseConfig.from_env())
    lock_connections = []
    connection = repository.connect()
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT r.id
                FROM public.invited_etf_runs AS r
                JOIN public.invited_etf_publications AS p ON p.id = r.publication_id
                WHERE r.id = ANY(%s)
                  AND (r.status = 'queued'
                       OR (r.status = 'running' AND r.lease_until <= clock_timestamp()))
                ORDER BY r.id
                """,
                (run_ids,),
            )
            eligible_ids = {row["id"] for row in cursor.fetchall()}
            cursor.execute(
                """
                SELECT count(*) AS count
                FROM public.invited_etf_runs AS r
                JOIN public.invited_etf_publications AS p ON p.id = r.publication_id
                WHERE r.status = 'queued'
                   OR (r.status = 'running' AND r.lease_until <= clock_timestamp())
                """
            )
            eligible_total = cursor.fetchone()["count"]
            assert eligible_ids == set(run_ids)
            assert eligible_total == 5
            expired_id = run_ids[-1]
            expired_token = uuid.uuid4()
            cursor.execute(
                """
                UPDATE public.invited_etf_runs
                SET status = 'running', result = NULL, error_code = NULL,
                    completed_at = NULL, worker_claimed_at = clock_timestamp() - interval '5 minutes',
                    claim_token = %s, lease_until = clock_timestamp() - interval '1 minute',
                    updated_at = clock_timestamp()
                WHERE id = %s AND status = 'queued'
                RETURNING id
                """,
                (expired_token, expired_id),
            )
            assert cursor.fetchone() is not None
        connection.commit()
    finally:
        connection.close()

    barrier = threading.Barrier(3)

    def claim():
        barrier.wait(timeout=15)
        return repository.claim_next()

    claims = []
    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [pool.submit(claim) for _ in range(3)]
            for future in futures:
                claims.append(future.result(timeout=60))
        active = [claim for claim in claims if claim is not None]
        assert len(active) == 2
        assert len({claim.run_id for claim in active}) == 2
        assert {claim.run_id for claim in active} <= set(run_ids)
        assert expired_id in {claim.run_id for claim in active}
        lock_connections.extend(claim.lock for claim in active)
    finally:
        for claim in claims:
            if claim is not None and claim.lock not in lock_connections:
                claim.lock.release()
        for lock in lock_connections:
            lock.release()

        reset = repository.connect()
        try:
            with reset.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE public.invited_etf_runs
                    SET status = 'queued', result = NULL, error_code = NULL,
                        completed_at = NULL, worker_claimed_at = NULL,
                        claim_token = NULL, lease_until = NULL, started_at = NULL,
                        updated_at = clock_timestamp()
                    WHERE id = ANY(%s)
                    """,
                    (run_ids,),
                )
            reset.commit()
        finally:
            reset.close()

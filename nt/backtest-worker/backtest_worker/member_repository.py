"""PostgreSQL boundary for the isolated invited synthetic-member worker."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID

from .member_synthetic import DATASET_VERSION, STRATEGY_VERSION

DATABASE_NAME = "lagrange_invited_synthetic"
DATABASE_USER = "worker"
_ADVISORY_NAMESPACE = 0x49564554  # ASCII-like "IVET", local to the isolated DB.
_ADMISSION_LOCK = (0x494D454D, 0)  # Serializes the run-lease capacity check and claim.
_DAILY_LOCK_SLOT = 0
_RUN_LOCK_SLOTS = (1, 2)
_MAX_ACTIVE_RUNS = 2
_RUN_LEASE_SECONDS = 180
_SEAT_ACCESS_LOCK = (190345720, 2)


class RepositoryError(RuntimeError):
    """Typed, non-sensitive failure at the invited worker database boundary."""


class _CapacityFull(Exception):
    """Internal transaction rollback when two live leases already exist."""


@dataclass(frozen=True)
class DatabaseConfig:
    host: str
    port: int
    dbname: str
    user: str
    password: str = field(repr=False)

    @classmethod
    def from_env(cls) -> "DatabaseConfig":
        if os.environ.get("INVITED_ETF_MODE") != "synthetic":
            raise RepositoryError("INVITED_ETF_MODE must be synthetic")
        host = os.environ.get("DB_HOST", "")
        if not host or any(char.isspace() for char in host):
            raise RepositoryError("DB_HOST is invalid")
        try:
            port = int(os.environ.get("DB_PORT", "5432"))
        except ValueError as exc:
            raise RepositoryError("DB_PORT is invalid") from exc
        if not 1 <= port <= 65535:
            raise RepositoryError("DB_PORT is invalid")
        dbname = os.environ.get("DB_NAME", "")
        user = os.environ.get("DB_USER", "")
        if dbname != DATABASE_NAME or user != DATABASE_USER:
            raise RepositoryError("worker database identity is not the isolated contract")
        password_file = os.environ.get("DB_PASSWORD_FILE", "")
        if not password_file:
            raise RepositoryError("DB_PASSWORD_FILE is required")
        try:
            lines = Path(password_file).read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError) as exc:
            raise RepositoryError("DB_PASSWORD_FILE cannot be read") from exc
        if len(lines) != 1 or not lines[0] or "\x00" in lines[0]:
            raise RepositoryError("DB_PASSWORD_FILE must contain one nonempty line")
        return cls(host=host, port=port, dbname=dbname, user=user, password=lines[0])


@dataclass
class SessionLock:
    connection: Any = field(repr=False)
    slot: int

    def alive(self) -> bool:
        try:
            with self.connection.cursor() as cursor:
                cursor.execute("SELECT 1 AS alive")
                return cursor.fetchone()["alive"] == 1
        except Exception:  # connection loss means the advisory lock is gone
            return False

    def release(self) -> None:
        try:
            with self.connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_advisory_unlock(%s, %s)",
                    (_ADVISORY_NAMESPACE, self.slot),
                )
        except Exception:
            pass
        try:
            self.connection.close()
        except Exception:
            pass


@dataclass
class ClaimedRun:
    run_id: UUID
    publication_id: UUID
    owner_user_id: UUID
    start_date: Any
    end_date: Any
    claim_token: UUID
    worker_claimed_at: Any
    publication_as_of: Any
    dataset_version: str
    strategy_version: str
    generator_commit: str
    dataset_fingerprint: str
    engine_version: str
    session_dates: tuple[str, ...]
    lock: SessionLock = field(repr=False)


class MemberRepository:
    """Small SQL adapter; all queries stay within member-only tables."""

    def __init__(self, config: DatabaseConfig):
        self.config = config

    def connect(self):
        try:
            import psycopg
            from psycopg.rows import dict_row

            connection = psycopg.connect(
                host=self.config.host,
                port=self.config.port,
                dbname=self.config.dbname,
                user=self.config.user,
                password=self.config.password,
                connect_timeout=5,
                application_name="invited-etf-worker",
                row_factory=dict_row,
                autocommit=True,
            )
            with connection.cursor() as cursor:
                cursor.execute("SELECT current_database() AS name")
                row = cursor.fetchone()
            if not row or row["name"] != DATABASE_NAME:
                connection.close()
                raise RepositoryError("connected database identity is not isolated")
            return connection
        except RepositoryError:
            raise
        except Exception as exc:
            raise RepositoryError("database connection unavailable") from exc

    def healthcheck(self) -> None:
        connection = self.connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """SELECT count(*) AS n
                       FROM information_schema.tables
                       WHERE table_schema='public'
                         AND table_name IN (
                           'invited_etf_publications', 'invited_etf_runs',
                           'invited_etf_daily_state', 'invited_etf_seat_assignments',
                           'invited_etf_access_grants'
                         )"""
                )
                if cursor.fetchone()["n"] != 5:
                    raise RepositoryError("invited worker schema is unavailable")
        finally:
            connection.close()

    def _try_lock(self, slot: int) -> SessionLock | None:
        connection = self.connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_try_advisory_lock(%s, %s) AS acquired",
                    (_ADVISORY_NAMESPACE, slot),
                )
                acquired = cursor.fetchone()["acquired"]
            if not acquired:
                connection.close()
                return None
            return SessionLock(connection, slot)
        except Exception:
            connection.close()
            raise

    def acquire_daily_lock(self) -> SessionLock | None:
        return self._try_lock(_DAILY_LOCK_SLOT)

    def acquire_run_slot(self) -> SessionLock | None:
        for slot in _RUN_LOCK_SLOTS:
            lock = self._try_lock(slot)
            if lock is not None:
                return lock
        return None

    def active_run_capacity_available(self) -> bool:
        connection = self.connect()
        try:
            with connection.transaction():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT pg_advisory_xact_lock(%s, %s)",
                        _ADMISSION_LOCK,
                    )
                    cursor.execute(
                        """SELECT count(*) AS count
                           FROM public.invited_etf_runs
                           WHERE status = 'running' AND lease_until > clock_timestamp()"""
                    )
                    return cursor.fetchone()["count"] < _MAX_ACTIVE_RUNS
        finally:
            connection.close()

    def claim_next(self) -> ClaimedRun | None:
        """Claim one eligible run while holding one of two global engine slots."""
        lock = self.acquire_run_slot()
        if lock is None:
            return None
        connection = lock.connection
        try:
            with connection.transaction():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT pg_advisory_xact_lock(%s, %s)",
                        _ADMISSION_LOCK,
                    )
                    cursor.execute(
                        """SELECT count(*) AS count
                           FROM public.invited_etf_runs
                           WHERE status = 'running' AND lease_until > clock_timestamp()"""
                    )
                    if cursor.fetchone()["count"] >= _MAX_ACTIVE_RUNS:
                        raise _CapacityFull
                    cursor.execute(
                        "SELECT pg_advisory_xact_lock(%s, %s)",
                        _SEAT_ACCESS_LOCK,
                    )
                    cursor.execute(
                        """
                        WITH candidate AS (
                            SELECT r.id
                            FROM public.invited_etf_runs AS r
                            JOIN public.invited_etf_publications AS p
                              ON p.id = r.publication_id
                            WHERE (
                                r.status = 'queued'
                                OR (r.status = 'running' AND r.lease_until <= clock_timestamp())
                            )
                              AND p.dataset_version = %s
                              AND p.strategy_version = %s
                              AND EXISTS (
                                  SELECT 1
                                  FROM public.invited_etf_seat_assignments AS s
                                  JOIN public.invited_etf_access_grants AS g
                                    ON g.seat_assignment_id = s.id
                                   AND g.user_id = s.user_id
                                  WHERE s.user_id = r.owner_user_id
                                    AND s.revoked_at IS NULL
                                    AND g.revoked_at IS NULL
                                    AND g.dataset_version = p.dataset_version
                                    AND g.use_kind = 'backtest'
                              )
                            ORDER BY
                                CASE WHEN r.status = 'running' THEN 0 ELSE 1 END,
                                r.created_at,
                                r.id
                            FOR UPDATE OF r SKIP LOCKED
                            LIMIT 1
                        ), claimed AS (
                            UPDATE public.invited_etf_runs AS r
                            SET status = 'running',
                                result = NULL,
                                error_code = NULL,
                                updated_at = clock_timestamp(),
                                started_at = clock_timestamp(),
                                worker_claimed_at = clock_timestamp(),
                                claim_token = gen_random_uuid(),
                                lease_until = clock_timestamp() + (%s * interval '1 second'),
                                completed_at = NULL
                            FROM candidate AS c
                            WHERE r.id = c.id
                            RETURNING r.*
                        )
                        SELECT r.id, r.publication_id, r.owner_user_id,
                               r.start_date, r.end_date, r.claim_token,
                               r.worker_claimed_at, p.as_of AS publication_as_of,
                               p.dataset_version, p.strategy_version,
                               p.generator_commit, p.dataset_fingerprint,
                               p.engine_version, p.session_dates
                        FROM claimed AS r
                        JOIN public.invited_etf_publications AS p ON p.id = r.publication_id
                        """,
                        (DATASET_VERSION, STRATEGY_VERSION, _RUN_LEASE_SECONDS),
                    )
                    row = cursor.fetchone()
            if row is None:
                lock.release()
                return None
            return ClaimedRun(
                run_id=row["id"],
                publication_id=row["publication_id"],
                owner_user_id=row["owner_user_id"],
                start_date=row["start_date"],
                end_date=row["end_date"],
                claim_token=row["claim_token"],
                worker_claimed_at=row["worker_claimed_at"],
                publication_as_of=row["publication_as_of"],
                dataset_version=row["dataset_version"],
                strategy_version=row["strategy_version"],
                generator_commit=row["generator_commit"],
                dataset_fingerprint=row["dataset_fingerprint"],
                engine_version=row["engine_version"],
                session_dates=tuple(row["session_dates"]),
                lock=lock,
            )
        except _CapacityFull:
            lock.release()
            return None
        except Exception as exc:
            lock.release()
            if isinstance(exc, RepositoryError):
                raise
            raise RepositoryError("run claim failed") from exc

    def claim_grant_active(self, claim: ClaimedRun) -> bool:
        connection = self.connect()
        try:
            with connection.transaction():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT pg_advisory_xact_lock(%s, %s)",
                        _SEAT_ACCESS_LOCK,
                    )
                    cursor.execute(
                        """
                        SELECT EXISTS (
                            SELECT 1
                            FROM public.invited_etf_runs AS r
                            JOIN public.invited_etf_publications AS p ON p.id = r.publication_id
                            JOIN public.invited_etf_seat_assignments AS s
                              ON s.user_id = r.owner_user_id AND s.revoked_at IS NULL
                            JOIN public.invited_etf_access_grants AS g
                              ON g.seat_assignment_id = s.id
                             AND g.user_id = r.owner_user_id
                             AND g.dataset_version = p.dataset_version
                             AND g.use_kind = 'backtest'
                             AND g.revoked_at IS NULL
                            WHERE r.id = %s AND r.claim_token = %s AND r.status = 'running'
                        ) AS active
                        """,
                        (claim.run_id, claim.claim_token),
                    )
                    return bool(cursor.fetchone()["active"])
        finally:
            connection.close()

    def heartbeat(self, claim: ClaimedRun) -> bool:
        connection = self.connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE public.invited_etf_runs
                    SET lease_until = clock_timestamp() + (%s * interval '1 second'),
                        updated_at = clock_timestamp()
                    WHERE id = %s AND status = 'running' AND claim_token = %s
                    RETURNING id
                    """,
                    (_RUN_LEASE_SECONDS, claim.run_id, claim.claim_token),
                )
                return cursor.fetchone() is not None
        finally:
            connection.close()

    def complete_run(self, claim: ClaimedRun, result: dict[str, Any]) -> str:
        """Lock the active grant through result commit; revoke wins the race."""
        connection = claim.lock.connection
        try:
            with connection.transaction():
                with connection.cursor() as cursor:
                    # Seat provisioning/revocation takes this same transaction
                    # lock before changing grants. Worker has SELECT only on
                    # those tables, so serialization comes from the advisory
                    # lock rather than row-lock privilege expansion.
                    cursor.execute(
                        "SELECT pg_advisory_xact_lock(%s, %s)",
                        _SEAT_ACCESS_LOCK,
                    )
                    cursor.execute(
                        """
                        SELECT s.id, g.id
                        FROM public.invited_etf_runs AS r
                        JOIN public.invited_etf_publications AS p ON p.id = r.publication_id
                        JOIN public.invited_etf_seat_assignments AS s
                          ON s.user_id = r.owner_user_id AND s.revoked_at IS NULL
                        JOIN public.invited_etf_access_grants AS g
                          ON g.seat_assignment_id = s.id
                         AND g.user_id = r.owner_user_id
                         AND g.dataset_version = p.dataset_version
                         AND g.use_kind = 'backtest'
                         AND g.revoked_at IS NULL
                        WHERE r.id = %s AND r.status = 'running' AND r.claim_token = %s
                        """,
                        (claim.run_id, claim.claim_token),
                    )
                    grant = cursor.fetchone()
                    if grant is None:
                        cursor.execute(
                            """
                            UPDATE public.invited_etf_runs
                            SET status = 'failed', result = NULL,
                                error_code = 'ACCESS_REVOKED',
                                updated_at = clock_timestamp(),
                                completed_at = clock_timestamp(),
                                claim_token = NULL, lease_until = NULL
                            WHERE id = %s AND status = 'running' AND claim_token = %s
                            RETURNING id
                            """,
                            (claim.run_id, claim.claim_token),
                        )
                        return "ACCESS_REVOKED" if cursor.fetchone() else "LOST_CLAIM"

                    from psycopg.types.json import Jsonb

                    cursor.execute(
                        """
                        UPDATE public.invited_etf_runs
                        SET status = 'completed', result = %s, error_code = NULL,
                            updated_at = clock_timestamp(), completed_at = clock_timestamp(),
                            claim_token = NULL, lease_until = NULL
                        WHERE id = %s AND status = 'running' AND claim_token = %s
                        RETURNING id
                        """,
                        (Jsonb(result), claim.run_id, claim.claim_token),
                    )
                    return "COMPLETED" if cursor.fetchone() else "LOST_CLAIM"
        except Exception as exc:
            raise RepositoryError("run completion failed") from exc

    def fail_run(self, claim: ClaimedRun, error_code: str) -> bool:
        if error_code not in {
            "ENGINE_UNAVAILABLE",
            "INPUT_INVALID",
            "CALCULATION_FAILED",
            "WORKER_TIMEOUT",
            "ACCESS_REVOKED",
        }:
            error_code = "CALCULATION_FAILED"
        connection = claim.lock.connection
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    UPDATE public.invited_etf_runs
                    SET status = 'failed', result = NULL, error_code = %s,
                        updated_at = clock_timestamp(), completed_at = clock_timestamp(),
                        claim_token = NULL, lease_until = NULL
                    WHERE id = %s AND status = 'running' AND claim_token = %s
                    RETURNING id
                    """,
                    (error_code, claim.run_id, claim.claim_token),
                )
                return cursor.fetchone() is not None
        except Exception as exc:
            raise RepositoryError("run failure update failed") from exc

    def read_daily_state(self) -> dict[str, Any]:
        connection = self.connect()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT d.*, p.as_of AS last_success_as_of
                    FROM public.invited_etf_daily_state AS d
                    LEFT JOIN public.invited_etf_publications AS p
                      ON p.id = d.last_success_publication_id
                    WHERE d.singleton = true
                    """
                )
                row = cursor.fetchone()
                if row is None:
                    raise RepositoryError("daily worker state is missing")
                return dict(row)
        finally:
            connection.close()

    def record_attempt(
        self,
        lock: SessionLock,
        as_of,
        expected_due,
        next_as_of,
        next_open,
        next_due,
    ) -> None:
        self._update_daily_state(
            lock,
            """
            expected_as_of = %s,
            expected_publication_due_at = %s,
            next_expected_as_of = %s,
            next_session_opens_at = %s,
            next_publication_due_at = %s,
            last_attempt_at = clock_timestamp(),
            last_error_code = NULL,
            updated_at = clock_timestamp()
            """,
            (as_of, expected_due, next_as_of, next_open, next_due),
        )

    def record_daily_failure(self, lock: SessionLock, error_code: str) -> None:
        if error_code not in {
            "ENGINE_UNAVAILABLE", "INPUT_INVALID", "CALCULATION_FAILED", "WORKER_TIMEOUT"
        }:
            error_code = "CALCULATION_FAILED"
        self._update_daily_state(
            lock,
            "last_error_code = %s, updated_at = clock_timestamp()",
            (error_code,),
        )

    def publish_daily(
        self,
        lock: SessionLock,
        publication: dict[str, Any],
    ) -> UUID:
        from psycopg.types.json import Jsonb

        connection = lock.connection
        try:
            with connection.transaction():
                with connection.cursor() as cursor:
                    cursor.execute(
                        """
                        INSERT INTO public.invited_etf_publications(
                            as_of, dataset_version, strategy_version, benchmark,
                            cost_assumption, earliest_start, targets, baseline,
                            generator_commit, dataset_fingerprint, engine_version,
                            session_dates
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (as_of, dataset_version, strategy_version) DO NOTHING
                        RETURNING id
                        """,
                        (
                            publication["as_of"],
                            DATASET_VERSION,
                            STRATEGY_VERSION,
                            publication["benchmark"],
                            Jsonb(publication["cost_assumption"]),
                            publication["earliest_start"],
                            Jsonb(publication["targets"]),
                            Jsonb(publication["baseline"]),
                            publication["generator_commit"],
                            publication["dataset_fingerprint"],
                            publication["engine_version"],
                            Jsonb(publication["session_dates"]),
                        ),
                    )
                    inserted = cursor.fetchone()
                    if inserted:
                        publication_id = inserted["id"]
                    else:
                        cursor.execute(
                            """
                            SELECT id, benchmark, cost_assumption, earliest_start,
                                   targets, baseline, generator_commit,
                                   dataset_fingerprint, engine_version, session_dates
                            FROM public.invited_etf_publications
                            WHERE as_of = %s AND dataset_version = %s AND strategy_version = %s
                            """,
                            (publication["as_of"], DATASET_VERSION, STRATEGY_VERSION),
                        )
                        prior = cursor.fetchone()
                        expected = (
                            publication["benchmark"],
                            publication["cost_assumption"],
                            publication["earliest_start"],
                            publication["targets"],
                            publication["baseline"],
                            publication["generator_commit"],
                            publication["dataset_fingerprint"],
                            publication["engine_version"],
                            publication["session_dates"],
                        )
                        actual = (
                            prior["benchmark"],
                            prior["cost_assumption"],
                            prior["earliest_start"],
                            prior["targets"],
                            prior["baseline"],
                            prior["generator_commit"],
                            prior["dataset_fingerprint"],
                            prior["engine_version"],
                            prior["session_dates"],
                        ) if prior else None
                        if actual != expected:
                            raise RepositoryError("immutable publication conflicts with recomputed values")
                        publication_id = prior["id"]
                    cursor.execute(
                        """
                        UPDATE public.invited_etf_daily_state
                        SET last_success_publication_id = CASE
                                WHEN (
                                    SELECT prior.as_of
                                    FROM public.invited_etf_publications AS prior
                                    WHERE prior.id = public.invited_etf_daily_state.last_success_publication_id
                                ) IS NULL
                                  OR (
                                    SELECT prior.as_of
                                    FROM public.invited_etf_publications AS prior
                                    WHERE prior.id = public.invited_etf_daily_state.last_success_publication_id
                                ) <= %s
                                THEN %s
                                ELSE last_success_publication_id
                            END,
                            last_error_code = NULL,
                            updated_at = clock_timestamp()
                        WHERE singleton = true AND dataset_version = %s
                        RETURNING singleton
                        """,
                        (publication["as_of"], publication_id, DATASET_VERSION),
                    )
                    if cursor.fetchone() is None:
                        raise RepositoryError("daily worker state is missing")
                    return publication_id
        except RepositoryError:
            raise
        except Exception as exc:
            raise RepositoryError("publication commit failed") from exc

    def _update_daily_state(self, lock: SessionLock, assignments: str, values: tuple) -> None:
        connection = lock.connection
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""UPDATE public.invited_etf_daily_state
                        SET {assignments}
                        WHERE singleton = true AND dataset_version = %s
                        RETURNING singleton""",
                    (*values, DATASET_VERSION),
                )
                if cursor.fetchone() is None:
                    raise RepositoryError("daily worker state is missing")
        except RepositoryError:
            raise
        except Exception as exc:
            raise RepositoryError("daily worker state update failed") from exc

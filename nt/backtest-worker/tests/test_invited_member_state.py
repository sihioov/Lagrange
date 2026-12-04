"""Offline regressions for EOD retries and monotone freshness state."""
from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

WORKER_ROOT = Path(__file__).resolve().parent.parent
NT_ROOT = WORKER_ROOT.parent
for path in (NT_ROOT, WORKER_ROOT):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from backtest_worker.invited_member import BacktestResult, InvitedMemberWorker  # noqa: E402

KST = ZoneInfo("Asia/Seoul")


class _Lock:
    def alive(self):
        return True

    def release(self):
        pass


class _Repository:
    def __init__(self):
        self.state = {
            "expected_as_of": None,
            "last_success_as_of": None,
            "last_attempt_at": None,
            "last_error_code": None,
        }
        self.record_attempt_count = 0

    def acquire_run_slot(self):
        return _Lock()

    def acquire_daily_lock(self):
        return _Lock()

    def active_run_capacity_available(self):
        return True

    def read_daily_state(self):
        return dict(self.state)

    def record_attempt(self, lock, as_of, due, next_as_of, next_open, next_due):
        self.record_attempt_count += 1
        self.state.update(
            expected_as_of=as_of,
            expected_publication_due_at=due,
            next_expected_as_of=next_as_of,
            next_session_opens_at=next_open,
            next_publication_due_at=next_due,
            last_attempt_at=datetime.now().astimezone(),
            last_error_code=None,
        )

    def record_daily_failure(self, lock, code):
        self.state["last_error_code"] = code

    def publish_daily(self, lock, publication):
        self.state["last_success_as_of"] = publication["as_of"]
        self.state["last_error_code"] = None


def _worker(monkeypatch, repository):
    monkeypatch.setenv("LAGRANGE_CODE_COMMIT", "1" * 40)
    return InvitedMemberWorker(repository=repository)


def test_failed_eod_is_not_retried_on_every_weekend_poll(monkeypatch):
    repository = _Repository()
    worker = _worker(monkeypatch, repository)
    calls = 0

    def fail(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        raise RuntimeError("synthetic calculation failed")

    worker._evaluate = fail
    saturday = datetime(2026, 12, 5, 10, 0, tzinfo=KST)

    assert worker.publish_once(now=saturday) == "failed:CALCULATION_FAILED"
    assert worker.publish_once(now=saturday + timedelta(minutes=2)) == "already_attempted"
    assert calls == 1
    assert repository.record_attempt_count == 1
    assert repository.state["expected_as_of"] == date(2026, 12, 4)


def test_explicit_stale_eod_date_cannot_regress_freshness_schedule(monkeypatch):
    repository = _Repository()
    monday = date(2026, 12, 7)
    repository.state.update(
        expected_as_of=monday,
        last_success_as_of=monday,
        last_attempt_at=datetime(2026, 12, 7, 16, 0, tzinfo=KST),
        next_expected_as_of=date(2026, 12, 8),
    )
    worker = _worker(monkeypatch, repository)
    worker._evaluate = lambda *_args, **_kwargs: BacktestResult(
        "2025-12-16", "2026-12-04", 1.0, -1.0
    )

    result = worker.publish_once(
        as_of=date(2026, 12, 4),
        retry=True,
        now=datetime(2026, 12, 8, 16, 0, tzinfo=KST),
    )

    assert result == "superseded"
    assert repository.state["expected_as_of"] == monday
    assert repository.state["next_expected_as_of"] == date(2026, 12, 8)
    assert repository.record_attempt_count == 0

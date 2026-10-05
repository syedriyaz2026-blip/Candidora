from datetime import timedelta

from backend.config import settings
from workers import runner


def test_retention_worker_is_disabled_by_default(monkeypatch):
    monkeypatch.setattr(settings(), "retention_enforcement_enabled", False)
    runner._last_retention_run = None
    assert runner.run_retention_if_due() == []


def test_retention_worker_runs_once_per_day(monkeypatch):
    monkeypatch.setattr(settings(), "retention_enforcement_enabled", True)
    calls = []
    monkeypatch.setattr(runner, "purge_expired_resumes", lambda db, now: calls.append(now) or ["resume"])
    monkeypatch.setattr(runner, "SessionLocal", lambda: _SessionContext())
    runner._last_retention_run = None
    first = runner.run_retention_if_due()
    second = runner.run_retention_if_due(now=runner._last_retention_run + timedelta(hours=1))
    assert first == ["resume"] and second == [] and len(calls) == 1


class _SessionContext:
    def __enter__(self):
        return object()

    def __exit__(self, *_args):
        return False

from datetime import datetime, timedelta, timezone

import pytest

from dataset_automation.scheduler import is_due


def test_never_run_before_is_always_due():
    assert is_due("monthly", None) is True


def test_recently_run_daily_is_not_due():
    now = datetime(2026, 7, 17, tzinfo=timezone.utc)
    last_modified = now - timedelta(hours=2)
    assert is_due("daily", last_modified, now=now) is False


def test_stale_daily_is_due():
    now = datetime(2026, 7, 17, tzinfo=timezone.utc)
    last_modified = now - timedelta(days=2)
    assert is_due("daily", last_modified, now=now) is True


def test_monthly_within_grace_window():
    now = datetime(2026, 7, 17, tzinfo=timezone.utc)
    last_modified = now - timedelta(days=30) + timedelta(hours=3)  # inside 6h grace
    assert is_due("monthly", last_modified, now=now) is True


def test_unknown_frequency_raises():
    with pytest.raises(ValueError):
        is_due("biweekly", None, now=datetime.now(timezone.utc))

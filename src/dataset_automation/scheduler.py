"""Frequency-based due-checks.

There's no separate state store: the OneDrive copy's own lastModifiedDateTime
is the source of truth for "when did this dataset last run." A dataset with
no file on OneDrive yet is always due (first run).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

FREQUENCY_INTERVALS = {
    "daily": timedelta(days=1),
    "weekly": timedelta(days=7),
    "fortnightly": timedelta(days=14),
    "monthly": timedelta(days=30),
    "quarterly": timedelta(days=91),
    "biannual": timedelta(days=182),
    "annual": timedelta(days=365),
}

# Small grace window so a job that runs a few hours late (or a scheduler
# that fires slightly early) doesn't get skipped for a whole extra cycle.
GRACE = timedelta(hours=6)


def is_due(frequency: str, last_modified: datetime | None, now: datetime | None = None) -> bool:
    interval = FREQUENCY_INTERVALS.get(frequency.lower())
    if interval is None:
        raise ValueError(f"unknown frequency {frequency!r}, expected one of {sorted(FREQUENCY_INTERVALS)}")

    if last_modified is None:
        return True

    now = now or datetime.now(timezone.utc)
    if last_modified.tzinfo is None:
        last_modified = last_modified.replace(tzinfo=timezone.utc)
    return now - last_modified >= interval - GRACE

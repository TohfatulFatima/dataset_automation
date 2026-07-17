"""Row-level dedup for refresh_mode=new_rows_only datasets.

Three key strategies (set per-row in the manifest via dedup_key_type):

- "date"  -- keep only rows whose dedup_key_column value is newer than the
             max value already present in the previous master file.
- "id"    -- keep only rows whose dedup_key_column value isn't already
             present in the previous master file (a transaction/record ID).
- "hash"  -- no reliable key column; hash every column's values per row and
             keep only rows whose hash hasn't been seen before. Breaks if
             the source lightly reformats previously-seen rows.
"""

from __future__ import annotations

import hashlib

import pandas as pd


def _row_hash(row: pd.Series) -> str:
    payload = "".join("" if pd.isna(v) else str(v) for v in row.values)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compute_new_rows(previous: pd.DataFrame | None, new: pd.DataFrame, key_type: str, key_column: str = "") -> pd.DataFrame:
    """Return the subset of `new` that isn't already represented in `previous`."""
    if previous is None or previous.empty:
        return new.copy()

    if key_type == "date":
        if key_column not in new.columns:
            raise ValueError(f"dedup_key_column {key_column!r} not found in downloaded data columns {list(new.columns)}")
        prev_dates = pd.to_datetime(previous.get(key_column), errors="coerce")
        new_dates = pd.to_datetime(new[key_column], errors="coerce")
        if prev_dates.dropna().empty:
            return new.copy()
        cutoff = prev_dates.max()
        return new[new_dates > cutoff].copy()

    if key_type == "id":
        if key_column not in new.columns:
            raise ValueError(f"dedup_key_column {key_column!r} not found in downloaded data columns {list(new.columns)}")
        seen_ids = set(previous.get(key_column, pd.Series(dtype=object)).dropna().astype(str))
        return new[~new[key_column].astype(str).isin(seen_ids)].copy()

    if key_type == "hash":
        seen_hashes = set(previous.apply(_row_hash, axis=1)) if not previous.empty else set()
        new_hashes = new.apply(_row_hash, axis=1)
        return new[~new_hashes.isin(seen_hashes)].copy()

    raise ValueError(f"unknown dedup_key_type {key_type!r}, expected 'date', 'id', or 'hash'")


def merge(previous: pd.DataFrame | None, new_rows: pd.DataFrame) -> pd.DataFrame:
    """Append newly-found rows onto the previous master table."""
    if previous is None or previous.empty:
        return new_rows.reset_index(drop=True)
    if new_rows.empty:
        return previous.reset_index(drop=True)
    return pd.concat([previous, new_rows], ignore_index=True, sort=False)

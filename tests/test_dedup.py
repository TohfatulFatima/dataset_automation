import pandas as pd

from dataset_automation.dedup import compute_new_rows, merge


def test_date_dedup_keeps_only_newer_rows():
    previous = pd.DataFrame({"report_date": ["2026-07-10", "2026-07-11"], "value": [1, 2]})
    new = pd.DataFrame({"report_date": ["2026-07-10", "2026-07-11", "2026-07-12"], "value": [1, 2, 3]})
    new_rows = compute_new_rows(previous, new, "date", "report_date")
    assert list(new_rows["report_date"]) == ["2026-07-12"]


def test_id_dedup_keeps_only_unseen_ids():
    previous = pd.DataFrame({"record_id": ["a1", "a2"], "value": [1, 2]})
    new = pd.DataFrame({"record_id": ["a1", "a2", "a3"], "value": [1, 2, 3]})
    new_rows = compute_new_rows(previous, new, "id", "record_id")
    assert list(new_rows["record_id"]) == ["a3"]


def test_hash_dedup_keeps_only_unseen_rows():
    previous = pd.DataFrame({"x": [1, 2], "y": ["a", "b"]})
    new = pd.DataFrame({"x": [1, 2, 3], "y": ["a", "b", "c"]})
    new_rows = compute_new_rows(previous, new, "hash")
    assert list(new_rows["x"]) == [3]


def test_no_previous_treats_all_rows_as_new():
    new = pd.DataFrame({"record_id": ["a1", "a2"], "value": [1, 2]})
    new_rows = compute_new_rows(None, new, "id", "record_id")
    assert len(new_rows) == 2


def test_merge_appends_new_rows_onto_previous():
    previous = pd.DataFrame({"record_id": ["a1"], "value": [1]})
    new_rows = pd.DataFrame({"record_id": ["a2"], "value": [2]})
    merged = merge(previous, new_rows)
    assert list(merged["record_id"]) == ["a1", "a2"]


def test_merge_with_no_previous_returns_new_rows():
    new_rows = pd.DataFrame({"record_id": ["a1"], "value": [1]})
    merged = merge(None, new_rows)
    assert list(merged["record_id"]) == ["a1"]

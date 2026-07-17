import textwrap
from pathlib import Path

import pytest
from openpyxl import Workbook

from dataset_automation.manifest import ManifestError, load_manifest

HEADERS = [
    "id", "name", "source_type", "url", "frequency", "refresh_mode",
    "dedup_key_type", "dedup_key_column", "download_selector", "consent_selectors",
    "output_filename", "onedrive_folder", "api_key_env", "tags", "notes",
]


def _write_xlsx(tmp_path: Path, rows: list[list]) -> Path:
    path = tmp_path / "datasets.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(HEADERS)
    for row in rows:
        ws.append(row)
    wb.save(path)
    return path


def _row(**overrides) -> list:
    base = {
        "id": "a", "name": "Dataset A", "source_type": "direct", "url": "https://example.com/a.csv",
        "frequency": "monthly", "refresh_mode": "full_redownload", "dedup_key_type": "",
        "dedup_key_column": "", "download_selector": "", "consent_selectors": "",
        "output_filename": "a.xlsx", "onedrive_folder": "Gov", "api_key_env": "", "tags": "gov",
        "notes": "",
    }
    base.update(overrides)
    return [base[h] for h in HEADERS]


def test_load_valid_xlsx_manifest(tmp_path):
    path = _write_xlsx(tmp_path, [_row(), _row(id="b", refresh_mode="new_rows_only", dedup_key_type="date", dedup_key_column="report_date")])
    entries = load_manifest(path)
    assert len(entries) == 2
    assert entries[0].id == "a"
    assert entries[1].refresh_mode == "new_rows_only"
    assert entries[1].dedup_key_column == "report_date"


def test_missing_required_column_raises(tmp_path):
    path = tmp_path / "bad.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["id", "name", "url"])
    ws.append(["a", "Dataset A", "https://example.com/a.csv"])
    wb.save(path)
    with pytest.raises(ManifestError):
        load_manifest(path)


def test_unknown_source_type_raises(tmp_path):
    path = _write_xlsx(tmp_path, [_row(source_type="ftp")])
    with pytest.raises(ManifestError):
        load_manifest(path)


def test_new_rows_only_requires_dedup_key_type(tmp_path):
    path = _write_xlsx(tmp_path, [_row(refresh_mode="new_rows_only", dedup_key_type="")])
    with pytest.raises(ManifestError):
        load_manifest(path)


def test_date_or_id_dedup_requires_key_column(tmp_path):
    path = _write_xlsx(tmp_path, [_row(refresh_mode="new_rows_only", dedup_key_type="date", dedup_key_column="")])
    with pytest.raises(ManifestError):
        load_manifest(path)


def test_duplicate_id_raises(tmp_path):
    path = _write_xlsx(tmp_path, [_row(), _row()])
    with pytest.raises(ManifestError):
        load_manifest(path)


def test_missing_file_raises():
    with pytest.raises(ManifestError):
        load_manifest("/nonexistent/path/datasets.xlsx")


def test_csv_manifest_still_supported(tmp_path):
    path = tmp_path / "datasets.csv"
    path.write_text(textwrap.dedent("""
        id,name,source_type,url
        a,Dataset A,direct,https://example.com/a.csv
    """).lstrip())
    entries = load_manifest(path)
    assert len(entries) == 1
    assert entries[0].frequency == "monthly"
    assert entries[0].refresh_mode == "full_redownload"

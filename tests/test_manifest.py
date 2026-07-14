import textwrap
from pathlib import Path

import pytest

from dataset_automation.manifest import ManifestError, load_manifest


def _write(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "datasets.csv"
    path.write_text(textwrap.dedent(content).lstrip())
    return path


def test_load_valid_manifest(tmp_path):
    path = _write(
        tmp_path,
        """
        id,name,source_type,url,output_format,output_filename,api_key_env,sha256,tags,notes
        a,Dataset A,direct,https://example.com/a.csv,csv,a.csv,,,gov,first
        b,Dataset B,ckan,https://example.com/dataset/b,,,,,"gov,census",second
        """,
    )
    entries = load_manifest(path)
    assert len(entries) == 2
    assert entries[0].id == "a"
    assert entries[1].tags == ["gov", "census"]


def test_missing_required_column_raises(tmp_path):
    path = _write(
        tmp_path,
        """
        id,name,url
        a,Dataset A,https://example.com/a.csv
        """,
    )
    with pytest.raises(ManifestError):
        load_manifest(path)


def test_unknown_source_type_raises(tmp_path):
    path = _write(
        tmp_path,
        """
        id,name,source_type,url
        a,Dataset A,ftp,https://example.com/a.csv
        """,
    )
    with pytest.raises(ManifestError):
        load_manifest(path)


def test_duplicate_id_raises(tmp_path):
    path = _write(
        tmp_path,
        """
        id,name,source_type,url
        a,Dataset A,direct,https://example.com/a.csv
        a,Dataset A2,direct,https://example.com/a2.csv
        """,
    )
    with pytest.raises(ManifestError):
        load_manifest(path)


def test_missing_file_raises():
    with pytest.raises(ManifestError):
        load_manifest("/nonexistent/path/datasets.csv")

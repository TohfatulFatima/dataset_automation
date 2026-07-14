"""Load and validate the dataset manifest CSV."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED_COLUMNS = {"id", "name", "source_type", "url"}
KNOWN_SOURCE_TYPES = {"direct", "ckan", "socrata", "kaggle", "huggingface"}


class ManifestError(ValueError):
    """Raised when the manifest file is malformed."""


@dataclass
class DatasetEntry:
    id: str
    name: str
    source_type: str
    url: str
    output_format: str = ""
    output_filename: str = ""
    api_key_env: str = ""
    sha256: str = ""
    tags: list[str] = field(default_factory=list)
    notes: str = ""

    @property
    def tag_set(self) -> set[str]:
        return set(self.tags)


def _parse_row(row: dict[str, str], line_no: int) -> DatasetEntry:
    missing = REQUIRED_COLUMNS - {k for k, v in row.items() if v and v.strip()}
    if missing:
        raise ManifestError(f"manifest row {line_no}: missing required field(s) {sorted(missing)}")

    source_type = row["source_type"].strip().lower()
    if source_type not in KNOWN_SOURCE_TYPES:
        raise ManifestError(
            f"manifest row {line_no} (id={row.get('id')!r}): unknown source_type "
            f"{source_type!r}, expected one of {sorted(KNOWN_SOURCE_TYPES)}"
        )

    tags_raw = (row.get("tags") or "").strip()
    tags = [t.strip() for t in tags_raw.split(",") if t.strip()] if tags_raw else []

    return DatasetEntry(
        id=row["id"].strip(),
        name=row["name"].strip(),
        source_type=source_type,
        url=row["url"].strip(),
        output_format=(row.get("output_format") or "").strip(),
        output_filename=(row.get("output_filename") or "").strip(),
        api_key_env=(row.get("api_key_env") or "").strip(),
        sha256=(row.get("sha256") or "").strip().lower(),
        tags=tags,
        notes=(row.get("notes") or "").strip(),
    )


def load_manifest(path: str | Path) -> list[DatasetEntry]:
    path = Path(path)
    if not path.exists():
        raise ManifestError(f"manifest file not found: {path}")

    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ManifestError(f"manifest file has no header row: {path}")
        missing_cols = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing_cols:
            raise ManifestError(f"manifest is missing required column(s): {sorted(missing_cols)}")

        entries: list[DatasetEntry] = []
        seen_ids: set[str] = set()
        for line_no, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue  # skip blank lines
            entry = _parse_row(row, line_no)
            if entry.id in seen_ids:
                raise ManifestError(f"duplicate dataset id {entry.id!r} at row {line_no}")
            seen_ids.add(entry.id)
            entries.append(entry)

    return entries

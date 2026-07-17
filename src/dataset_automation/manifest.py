"""Load and validate the dataset manifest (.xlsx or .csv)."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

REQUIRED_COLUMNS = {"id", "name", "source_type", "url"}
KNOWN_SOURCE_TYPES = {"direct", "ckan", "socrata", "browser"}
KNOWN_FREQUENCIES = {"daily", "weekly", "fortnightly", "monthly", "quarterly", "biannual", "annual"}
KNOWN_REFRESH_MODES = {"new_rows_only", "full_redownload"}
KNOWN_DEDUP_KEY_TYPES = {"date", "id", "hash", ""}

ALL_COLUMNS = [
    "id", "name", "source_type", "url", "frequency", "refresh_mode",
    "dedup_key_type", "dedup_key_column", "download_selector", "consent_selectors",
    "output_filename", "onedrive_folder", "api_key_env", "tags", "notes",
]


class ManifestError(ValueError):
    """Raised when the manifest file is malformed."""


@dataclass
class DatasetEntry:
    id: str
    name: str
    source_type: str
    url: str
    frequency: str = "monthly"
    refresh_mode: str = "full_redownload"
    dedup_key_type: str = ""
    dedup_key_column: str = ""
    download_selector: str = ""
    consent_selectors: list[str] = field(default_factory=list)
    output_filename: str = ""
    onedrive_folder: str = ""
    api_key_env: str = ""
    tags: list[str] = field(default_factory=list)
    notes: str = ""

    @property
    def tag_set(self) -> set[str]:
        return set(self.tags)


def _split_list(value: str) -> list[str]:
    value = (value or "").strip()
    return [v.strip() for v in value.split(",") if v.strip()] if value else []


def _parse_row(row: dict[str, str], line_no: int) -> DatasetEntry:
    def get(key: str) -> str:
        return str(row.get(key) or "").strip()

    missing = REQUIRED_COLUMNS - {k for k in REQUIRED_COLUMNS if get(k)}
    if missing:
        raise ManifestError(f"manifest row {line_no}: missing required field(s) {sorted(missing)}")

    source_type = get("source_type").lower()
    if source_type not in KNOWN_SOURCE_TYPES:
        raise ManifestError(
            f"manifest row {line_no} (id={get('id')!r}): unknown source_type "
            f"{source_type!r}, expected one of {sorted(KNOWN_SOURCE_TYPES)}"
        )

    frequency = (get("frequency") or "monthly").lower()
    if frequency not in KNOWN_FREQUENCIES:
        raise ManifestError(
            f"manifest row {line_no} (id={get('id')!r}): unknown frequency {frequency!r}, "
            f"expected one of {sorted(KNOWN_FREQUENCIES)}"
        )

    refresh_mode = (get("refresh_mode") or "full_redownload").lower()
    if refresh_mode not in KNOWN_REFRESH_MODES:
        raise ManifestError(
            f"manifest row {line_no} (id={get('id')!r}): unknown refresh_mode {refresh_mode!r}, "
            f"expected one of {sorted(KNOWN_REFRESH_MODES)}"
        )

    dedup_key_type = get("dedup_key_type").lower()
    if dedup_key_type not in KNOWN_DEDUP_KEY_TYPES:
        raise ManifestError(
            f"manifest row {line_no} (id={get('id')!r}): unknown dedup_key_type {dedup_key_type!r}, "
            f"expected one of {sorted(t for t in KNOWN_DEDUP_KEY_TYPES if t)}"
        )
    if refresh_mode == "new_rows_only" and not dedup_key_type:
        raise ManifestError(
            f"manifest row {line_no} (id={get('id')!r}): refresh_mode=new_rows_only requires "
            f"dedup_key_type (date/id/hash)"
        )
    if dedup_key_type in ("date", "id") and not get("dedup_key_column"):
        raise ManifestError(
            f"manifest row {line_no} (id={get('id')!r}): dedup_key_type={dedup_key_type!r} requires "
            f"dedup_key_column (the column name to key on)"
        )

    return DatasetEntry(
        id=get("id"),
        name=get("name"),
        source_type=source_type,
        url=get("url"),
        frequency=frequency,
        refresh_mode=refresh_mode,
        dedup_key_type=dedup_key_type,
        dedup_key_column=get("dedup_key_column"),
        download_selector=get("download_selector"),
        consent_selectors=_split_list(get("consent_selectors")),
        output_filename=get("output_filename"),
        onedrive_folder=get("onedrive_folder"),
        api_key_env=get("api_key_env"),
        tags=_split_list(get("tags")),
        notes=get("notes"),
    )


def _rows_from_csv(path: Path):
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ManifestError(f"manifest file has no header row: {path}")
        missing_cols = REQUIRED_COLUMNS - set(reader.fieldnames)
        if missing_cols:
            raise ManifestError(f"manifest is missing required column(s): {sorted(missing_cols)}")
        for line_no, row in enumerate(reader, start=2):
            if any((v or "").strip() for v in row.values()):
                yield line_no, row


def _rows_from_xlsx(path: Path):
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise ManifestError("reading .xlsx manifests requires 'openpyxl' (pip install openpyxl)") from exc

    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header = [str(h).strip() if h is not None else "" for h in next(rows_iter)]
    except StopIteration:
        raise ManifestError(f"manifest file has no header row: {path}")

    missing_cols = REQUIRED_COLUMNS - set(header)
    if missing_cols:
        raise ManifestError(f"manifest is missing required column(s): {sorted(missing_cols)}")

    for line_no, values in enumerate(rows_iter, start=2):
        if values is None or not any(v not in (None, "") for v in values):
            continue
        row = {header[i]: values[i] for i in range(len(header)) if i < len(values)}
        yield line_no, row


def load_manifest(path: str | Path) -> list[DatasetEntry]:
    path = Path(path)
    if not path.exists():
        raise ManifestError(f"manifest file not found: {path}")

    if path.suffix.lower() in (".xlsx", ".xlsm"):
        row_source = _rows_from_xlsx(path)
    elif path.suffix.lower() == ".csv":
        row_source = _rows_from_csv(path)
    else:
        raise ManifestError(f"unsupported manifest file type {path.suffix!r} (use .xlsx or .csv): {path}")

    entries: list[DatasetEntry] = []
    seen_ids: set[str] = set()
    for line_no, row in row_source:
        entry = _parse_row(row, line_no)
        if entry.id in seen_ids:
            raise ManifestError(f"duplicate dataset id {entry.id!r} at row {line_no}")
        seen_ids.add(entry.id)
        entries.append(entry)

    return entries

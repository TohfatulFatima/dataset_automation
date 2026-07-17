"""CLI entrypoint: python -m dataset_automation.cli --manifest manifests/datasets.xlsx"""

from __future__ import annotations

import argparse
import logging
import sys
import tempfile
from pathlib import Path

from dataset_automation.downloader import run
from dataset_automation.manifest import ManifestError, load_manifest
from dataset_automation.onedrive import OneDriveClient


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Automate downloading datasets and syncing them to OneDrive.")
    parser.add_argument("--manifest", default="manifests/datasets.xlsx", help="path to the manifest (.xlsx or .csv)")
    parser.add_argument("--workdir", default=None, help="local scratch directory for in-flight downloads (default: a temp dir)")
    parser.add_argument("--only", nargs="*", default=None, help="only process these dataset ids")
    parser.add_argument("--tags", nargs="*", default=None, help="only process datasets matching any of these tags")
    parser.add_argument("--workers", type=int, default=4, help="number of parallel jobs")
    parser.add_argument("--force", action="store_true", help="run even if not due yet per frequency, and ignore the OneDrive due-check")
    parser.add_argument("--dry-run", action="store_true", help="validate the manifest and print what would run, without downloading or uploading anything")
    parser.add_argument("--verbose", "-v", action="store_true", help="enable debug logging")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    logger = logging.getLogger("dataset_automation")

    try:
        entries = load_manifest(args.manifest)
    except ManifestError as exc:
        logger.error("manifest error: %s", exc)
        return 2

    if args.only:
        wanted = set(args.only)
        entries = [e for e in entries if e.id in wanted]
        missing = wanted - {e.id for e in entries}
        if missing:
            logger.warning("requested ids not found in manifest: %s", sorted(missing))

    if args.tags:
        wanted_tags = set(args.tags)
        entries = [e for e in entries if e.tag_set & wanted_tags]

    if not entries:
        logger.error("no dataset entries selected (check --only/--tags filters and manifest contents)")
        return 2

    logger.info("loaded %d dataset entr%s from %s", len(entries), "y" if len(entries) == 1 else "ies", args.manifest)

    onedrive = OneDriveClient()

    with tempfile.TemporaryDirectory(prefix="dataset-automation-") as tmp:
        workdir = Path(args.workdir) if args.workdir else Path(tmp)
        results = run(entries, workdir, onedrive, workers=args.workers, dry_run=args.dry_run, force=args.force)

    ok = [r for r in results if r.status == "ok"]
    skipped = [r for r in results if r.status == "skipped"]
    failed = [r for r in results if r.status == "failed"]

    for r in failed:
        logger.error("FAILED  %-40s %s", r.id, r.error)
    for r in skipped:
        logger.info("SKIPPED %-40s %s", r.id, r.error)
    for r in ok:
        added = f"+{r.rows_added} rows" if r.rows_added is not None else ""
        logger.info("OK      %-40s %s %s (%d rows total, %.1fs)", r.id, r.remote_path, added, r.rows_total or 0, r.duration_s)

    logger.info(
        "summary: %d ok, %d skipped, %d failed (of %d total)",
        len(ok), len(skipped), len(failed), len(results),
    )

    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Download BetterGov.ph Philippine Public Audits datasets from public Cloudflare R2.

Downloads normalized SQLite warehouses, CSV exports, provenance/audit manifests,
and (optionally) official Commission on Audit (COA) source PDFs into ``data/``
with zero third-party dependencies.

Examples:
  # Download SQLite warehouses, all 19 CSVs, and provenance/audit manifests (default)
  python3 scripts/download_datasets.py

  # Download only the SQLite warehouses (~144 MB total)
  python3 scripts/download_datasets.py --sqlite

  # Download only the 19 normalized CSV tables + manifests
  python3 scripts/download_datasets.py --csv --manifests

  # Also download CY 2025 NGA official COA PDFs with SHA-256 verification
  python3 scripts/download_datasets.py --pdfs --scope nga --year 2025

  # Preview what would be downloaded without writing files
  python3 scripts/download_datasets.py --all --dry-run
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import os
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BASE_URL = "https://audits-assets.bettergov.ph"
USER_AGENT = "bettergov-audits-downloader/1.0 (+https://github.com/bettergovph/audits)"

SQLITE_SPECS = [
    ("sqlite/nga_financials.sqlite", "data/nga_financials.sqlite"),
    ("sqlite/lgu_financials.sqlite", "data/lgu_financials.sqlite"),
]

NGA_CSV_FILES = [
    "nga_departments.csv",
    "nga_dept_financial_summary.csv",
    "nga_dept_fs_lines.csv",
    "nga_agencies.csv",
    "nga_agency_aliases.csv",
    "nga_agency_saaodb.csv",
    "nga_agency_schedules.csv",
    "nga_audit_opinions.csv",
    "nga_audit_findings.csv",
    "nga_prior_year_recs.csv",
    "nga_overdraft_allotments.csv",
    "nga_commitment_fees.csv",
    "nga_source_reports.csv",
]

LGU_CSV_FILES = [
    "lgus_enriched.csv",
    "lgu_financial_profiles.csv",
    "lgu_historical_line_items.csv",
    "barangay_financial_profiles.csv",
    "lgu_audit_opinions.csv",
    "lgu_audit_findings.csv",
]

MANIFEST_SPECS = [
    ("manifests/data_sources_manifest.csv", "data/data_sources_manifest.csv"),
    ("manifests/cross_check_audit.csv", "data/cross_check_audit.csv"),
    ("manifests/sources_methodology.json", "data/sources_methodology.json"),
]


@dataclass(frozen=True)
class DownloadItem:
    url: str
    dest: Path
    expected_sha256: str | None = None
    expected_bytes: int | None = None


def sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of an existing local file."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def fetch_bytes(url: str, timeout: int = 60) -> bytes:
    """Fetch small text/CSV metadata directly into memory."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def download_one(item: DownloadItem, force: bool = False) -> tuple[str, Path, int]:
    """Download one item safely via a temporary file, validating SHA-256 if provided."""
    if item.dest.exists() and not force:
        if item.expected_sha256:
            if sha256_file(item.dest).lower() == item.expected_sha256.lower():
                return "skipped (verified)", item.dest, item.dest.stat().st_size
        elif item.dest.stat().st_size > 0:
            return "skipped (exists)", item.dest, item.dest.stat().st_size

    item.dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = item.dest.with_suffix(item.dest.suffix + ".part")
    digest = hashlib.sha256()
    total = 0

    req = urllib.request.Request(item.url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp, tmp_path.open("wb") as out:
            while True:
                chunk = resp.read(1024 * 512)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                total += len(chunk)

        if item.expected_sha256 and digest.hexdigest().lower() != item.expected_sha256.lower():
            tmp_path.unlink(missing_ok=True)
            raise ValueError(
                f"SHA-256 mismatch for {item.url}: expected {item.expected_sha256}, got {digest.hexdigest()}"
            )

        os.replace(tmp_path, item.dest)
        return "downloaded", item.dest, total
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def load_manifest_rows(
    base_url: str, manifest_path: Path, dry_run: bool, force: bool
) -> list[dict[str, str]]:
    """Read data_sources_manifest.csv locally or fetch it from R2 if absent."""
    if manifest_path.exists() and not force:
        text = manifest_path.read_text(encoding="utf-8")
    elif dry_run:
        url = f"{base_url}/manifests/data_sources_manifest.csv"
        text = fetch_bytes(url).decode("utf-8")
    else:
        url = f"{base_url}/manifests/data_sources_manifest.csv"
        download_one(DownloadItem(url=url, dest=manifest_path), force=force)
        text = manifest_path.read_text(encoding="utf-8")

    return list(csv.DictReader(io.StringIO(text)))


def filter_pdf_items(
    rows: Iterable[dict[str, str]],
    base_url: str,
    out_dir: Path,
    scope: str | None,
    year: int | None,
) -> list[DownloadItem]:
    """Build DownloadItem entries for COA source PDFs from manifest rows."""
    items: list[DownloadItem] = []
    for row in rows:
        row_scope = (row.get("scope") or "").strip().lower()
        row_year_str = (row.get("year") or "").strip()
        row_year = int(row_year_str) if row_year_str.isdigit() else None
        filename = (row.get("filename") or "").strip()
        if not row_scope or not filename:
            continue
        if scope and row_scope != scope.lower():
            continue
        if year is not None and row_year != year:
            continue

        rel_key = f"pdfs/{row_scope}/{filename}"
        url = f"{base_url}/{rel_key}"
        sha = (row.get("sha256") or "").strip() or None
        size_str = (row.get("size_bytes") or "").strip()
        size_bytes = int(size_str) if size_str.isdigit() else None
        items.append(
            DownloadItem(
                url=url,
                dest=out_dir / "source_pdfs" / row_scope / filename,
                expected_sha256=sha,
                expected_bytes=size_bytes,
            )
        )
    return items


def fmt_mb(num_bytes: int) -> str:
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Download BetterGov.ph Philippine Public Audits datasets from public Cloudflare R2."
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help=f"Public R2 base URL (default: {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "data",
        help="Target data directory (default: ./data)",
    )
    parser.add_argument(
        "--sqlite",
        action="store_true",
        help="Download both SQLite warehouses (nga_financials.sqlite & lgu_financials.sqlite)",
    )
    parser.add_argument(
        "--csv",
        action="store_true",
        help="Download all 19 normalized CSV exports (13 NGA + 6 LGU)",
    )
    parser.add_argument(
        "--manifests",
        action="store_true",
        help="Download provenance, cross-check, and methodology manifests",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Download --sqlite, --csv, and --manifests (add --pdfs to also pull all 100 COA PDFs / 783 MB)",
    )
    parser.add_argument(
        "--pdfs",
        action="store_true",
        help="Download official COA source PDFs listed in data_sources_manifest.csv (verified by SHA-256)",
    )
    parser.add_argument(
        "--scope",
        choices=["nga", "lgu"],
        help="Filter --pdfs by scope (nga or lgu)",
    )
    parser.add_argument(
        "--year",
        type=int,
        help="Filter --pdfs by fiscal year (e.g., 2025)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Concurrent download workers (default: 4)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download files even if they already exist locally",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print files that would be downloaded without writing to disk",
    )
    args = parser.parse_args()

    if not any([args.sqlite, args.csv, args.manifests, args.all, args.pdfs]):
        args.all = True

    if args.all:
        args.sqlite = True
        args.csv = True
        args.manifests = True

    base_url = args.base_url.rstrip("/")
    out_dir = args.out_dir.resolve()
    items: list[DownloadItem] = []
    seen_dests: set[Path] = set()

    def add_item(item: DownloadItem) -> None:
        if item.dest not in seen_dests:
            seen_dests.add(item.dest)
            items.append(item)

    if args.manifests:
        for key, rel_dest in MANIFEST_SPECS:
            dest = out_dir / Path(rel_dest).relative_to("data")
            add_item(DownloadItem(url=f"{base_url}/{key}", dest=dest))

    if args.sqlite:
        for key, rel_dest in SQLITE_SPECS:
            dest = out_dir / Path(rel_dest).relative_to("data")
            add_item(DownloadItem(url=f"{base_url}/{key}", dest=dest))

    if args.csv:
        for fname in NGA_CSV_FILES:
            add_item(
                DownloadItem(
                    url=f"{base_url}/csv/nga/{fname}",
                    dest=out_dir / "nga_all" / fname,
                )
            )
        for fname in LGU_CSV_FILES:
            add_item(
                DownloadItem(
                    url=f"{base_url}/csv/lgu/{fname}",
                    dest=out_dir / fname,
                )
            )

    if args.pdfs:
        manifest_dest = out_dir / "data_sources_manifest.csv"
        try:
            rows = load_manifest_rows(
                base_url=base_url,
                manifest_path=manifest_dest,
                dry_run=args.dry_run,
                force=args.force,
            )
        except (urllib.error.URLError, OSError) as exc:
            print(f"ERROR: Could not load data_sources_manifest.csv: {exc}", file=sys.stderr)
            sys.exit(1)

        pdf_items = filter_pdf_items(
            rows=rows,
            base_url=base_url,
            out_dir=out_dir,
            scope=args.scope,
            year=args.year,
        )
        for item in pdf_items:
            add_item(item)

    if not items:
        print("No matching datasets selected.")
        return

    if args.dry_run:
        print(f"Dry run: {len(items)} file(s) would be downloaded into {out_dir}:")
        known_bytes = 0
        for item in items:
            rel = item.dest.relative_to(out_dir)
            size_note = f" ({fmt_mb(item.expected_bytes)})" if item.expected_bytes else ""
            if item.expected_bytes:
                known_bytes += item.expected_bytes
            print(f"  {item.url} -> data/{rel}{size_note}")
        if known_bytes:
            print(f"Total PDF payload size: {fmt_mb(known_bytes)}")
        return

    print(f"Downloading up to {len(items)} file(s) from {base_url} using {args.workers} workers...")
    downloaded = 0
    skipped = 0
    failed = 0
    total_bytes = 0

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        future_map = {pool.submit(download_one, item, args.force): item for item in items}
        for idx, fut in enumerate(as_completed(future_map), start=1):
            item = future_map[fut]
            rel = item.dest.relative_to(out_dir)
            try:
                status, _, size = fut.result()
                total_bytes += size
                if status.startswith("skipped"):
                    skipped += 1
                else:
                    downloaded += 1
                print(f"  [{idx}/{len(items)}] {status}: data/{rel} ({fmt_mb(size)})")
            except Exception as exc:
                failed += 1
                print(f"  [{idx}/{len(items)}] FAILED: data/{rel}: {exc}", file=sys.stderr)

    print(
        f"\nDone: {downloaded} downloaded, {skipped} skipped, {failed} failed ({fmt_mb(total_bytes)} total accounted)."
    )
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()

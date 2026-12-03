#!/usr/bin/env python3
"""
Parallel Cloudflare R2 uploader for audits.bettergov.ph.

Uploads:
  1. All 53 National (NGA) source PDFs from COA_NGA_AFR_1997-2025.zip -> pdfs/nga/<filename>
  2. All 47 Local (LGU) source PDFs from COA_LGU_AFR_2002-2025.zip  -> pdfs/lgu/<filename>
  3. Both SQLite warehouses (nga_financials.sqlite, lgu_financials.sqlite) -> sqlite/<filename>
  4. All 19 normalized CSV exports (13 NGA + 6 LGU) -> csv/{nga,lgu}/<filename>
  5. Audit & provenance manifests (data_sources_manifest.csv, cross_check_audit.csv, sources_methodology.json) -> manifests/<filename>

Usage:
  export CLOUDFLARE_API_TOKEN=... CLOUDFLARE_ACCOUNT_ID=...
  python3 scripts/upload_audits_to_r2.py
  python3 scripts/upload_audits_to_r2.py --manifests-only
  python3 scripts/upload_audits_to_r2.py --data-only
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
R2_BUCKET = os.environ.get("R2_BUCKET", "audits")

NGA_ZIP = ROOT / "COA_NGA_AFR_1997-2025.zip"
LGU_ZIP = ROOT / "COA_LGU_AFR_2002-2025.zip"

LGU_CSV_FILES = [
    "lgus_enriched.csv",
    "lgu_financial_profiles.csv",
    "lgu_historical_line_items.csv",
    "barangay_financial_profiles.csv",
    "lgu_audit_opinions.csv",
    "lgu_audit_findings.csv",
]

MANIFEST_SPECS = [
    (ROOT / "data" / "data_sources_manifest.csv", "manifests/data_sources_manifest.csv", "text/csv; charset=utf-8"),
    (ROOT / "data" / "cross_check_audit.csv", "manifests/cross_check_audit.csv", "text/csv; charset=utf-8"),
    (ROOT / "web" / "public" / "data" / "sources_methodology.json", "manifests/sources_methodology.json", "application/json; charset=utf-8"),
]


def put_file(file_path: Path, r2_key: str, content_type: str, retries: int = 3) -> tuple[str, int, str]:
    """Upload a local file to Cloudflare R2 using wrangler with retries."""
    size = file_path.stat().st_size
    last_err = ""
    for attempt in range(1, retries + 1):
        proc = subprocess.run(
            [
                "npx",
                "--yes",
                "wrangler",
                "r2",
                "object",
                "put",
                f"{R2_BUCKET}/{r2_key}",
                "--file",
                str(file_path),
                "--content-type",
                content_type,
                "--remote",
            ],
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            return r2_key, size, "ok"
        last_err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
        if attempt < retries:
            time.sleep(1.5 * attempt)
    raise RuntimeError(f"Failed uploading {r2_key} after {retries} attempts: {last_err}")


def upload_zip_pdf(zip_path: Path, member: str, r2_key: str) -> tuple[str, int, str]:
    """Extract a single PDF from a ZIP to a temp directory, upload to R2, and clean up."""
    fname = Path(member).name
    with tempfile.TemporaryDirectory() as td:
        tmp_pdf = Path(td) / fname
        with zipfile.ZipFile(zip_path) as zf, zf.open(member) as src, tmp_pdf.open("wb") as dst:
            while True:
                chunk = src.read(1024 * 1024)
                if not chunk:
                    break
                dst.write(chunk)
        return put_file(tmp_pdf, r2_key, "application/pdf")


def main() -> None:
    parser = argparse.ArgumentParser(description="Upload COA NGA & LGU audit assets to Cloudflare R2")
    parser.add_argument("--manifests-only", action="store_true", help="Upload only the manifests/* files")
    parser.add_argument("--data-only", action="store_true", help="Upload SQLite DBs, CSV exports, and manifests/* (skip unchanged source PDFs)")
    parser.add_argument("--workers", type=int, default=6, help="Concurrent upload workers (default: 6)")
    args = parser.parse_args()

    if not os.environ.get("CLOUDFLARE_API_TOKEN"):
        print("ERROR: CLOUDFLARE_API_TOKEN is not set. Export CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID first.", file=sys.stderr)
        sys.exit(1)

    t0 = time.time()
    tasks: list[tuple[str, tuple]] = []

    if not args.manifests_only:
        if not args.data_only:
            for scope, zpath in (("nga", NGA_ZIP), ("lgu", LGU_ZIP)):
                with zipfile.ZipFile(zpath) as zf:
                    members = sorted(
                        i.filename
                        for i in zf.infolist()
                        if i.filename.lower().endswith(".pdf") and "__MACOSX" not in i.filename
                    )
                for m in members:
                    fname = Path(m).name
                    tasks.append(("zip", (zpath, m, f"pdfs/{scope}/{fname}")))

        for db_name in ("nga_financials.sqlite", "lgu_financials.sqlite"):
            p = ROOT / "data" / db_name
            if p.exists():
                tasks.append(("file", (p, f"sqlite/{db_name}", "application/vnd.sqlite3")))

        for p in sorted((ROOT / "data" / "nga_all").glob("*.csv")):
            tasks.append(("file", (p, f"csv/nga/{p.name}", "text/csv; charset=utf-8")))

        for fname in LGU_CSV_FILES:
            p = ROOT / "data" / fname
            if p.exists():
                tasks.append(("file", (p, f"csv/lgu/{fname}", "text/csv; charset=utf-8")))

    for path, key, ct in MANIFEST_SPECS:
        if path.exists():
            tasks.append(("file", (path, key, ct)))

    print(f"Uploading {len(tasks)} objects to r2://{R2_BUCKET}/ using {args.workers} workers...")
    uploaded = 0
    failed = 0
    total_bytes = 0

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        fut_map = {}
        for kind, spec in tasks:
            if kind == "zip":
                fut = ex.submit(upload_zip_pdf, *spec)
                key = spec[2]
            else:
                fut = ex.submit(put_file, *spec)
                key = spec[1]
            fut_map[fut] = key

        for fut in as_completed(fut_map):
            key = fut_map[fut]
            try:
                _, size, _ = fut.result()
                uploaded += 1
                total_bytes += size
                if uploaded % 15 == 0 or uploaded == len(tasks):
                    print(f"  [{uploaded}/{len(tasks)}] uploaded ({total_bytes / (1024 * 1024):.1f} MB so far; latest: {key})")
            except Exception as exc:
                failed += 1
                print(f"  [FAIL] {key}: {exc}", file=sys.stderr)

    elapsed = time.time() - t0
    print(f"\nR2 upload finished in {elapsed:.1f}s: {uploaded} succeeded, {failed} failed, {total_bytes / (1024 * 1024):.2f} MB total.")
    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()

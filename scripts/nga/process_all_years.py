"""Parallel multi-year processor for COA NGA Annual Financial Reports (1997-2025).

Processes each year into an isolated per-year SQLite DB (`data/nga_years/{year}.sqlite`)
and reconciliation JSON (`data/nga_years/{year}_recon.json`) using ProcessPoolExecutor.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import sqlite3
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.nga.common import SCHEMA_PATH, EntityRegistry, extract_nga_pdfs, get_year_spec
from scripts.nga.detect_sections import detect_vol1_sections, detect_vol2_sections
from scripts.nga.parse_legacy_1997_2001 import parse_legacy_1997_2000, parse_legacy_2001
from scripts.nga.parse_vol1_audit import parse_vol1_audit
from scripts.nga.parse_vol2_agencies import parse_vol2_agencies_and_schedules
from scripts.nga.parse_vol2_fs import parse_vol2_financial_statements

YEARS_DIR = ROOT / "data" / "nga_years"


def _parse_years_arg(spec_str: str) -> list[int]:
    years: set[int] = set()
    for part in spec_str.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            for y in range(int(a), int(b) + 1):
                years.add(y)
        else:
            years.add(int(part))
    return sorted(years, reverse=True)


def _record_source(
    conn: sqlite3.Connection,
    year: int,
    vol: str,
    meta: dict,
    filename: str,
    standard: str,
    unit: str = "thousand_pesos",
    scale_factor: int = 1000,
) -> None:
    conn.execute(
        """INSERT INTO nga_source_reports
           (fiscal_year, volume, filename, sha256, page_count, accounting_standard, reported_unit, scale_factor)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (year, vol, filename, meta["sha256"], meta["page_count"], standard, unit, scale_factor),
    )


def process_single_year(year: int, force: bool = False) -> dict:
    """Process one fiscal year into data/nga_years/{year}.sqlite and return compact summary."""
    t0 = time.perf_counter()
    YEARS_DIR.mkdir(parents=True, exist_ok=True)
    db_path = YEARS_DIR / f"{year}.sqlite"
    recon_path = YEARS_DIR / f"{year}_recon.json"

    if db_path.exists() and recon_path.exists() and not force:
        recon = json.loads(recon_path.read_text())
        return {
            "year": year,
            "cached": True,
            "standard": recon.get("standard"),
            "depts": recon.get("depts", 0),
            "fs_lines": recon.get("fs_lines", 0),
            "assets_diff_pct": recon.get("assets_diff_pct"),
            "saaodb_rows": recon.get("saaodb_rows", 0),
            "saaodb_diff_pct": recon.get("saaodb_diff_pct"),
            "sched_rows": recon.get("sched_rows", 0),
            "opinions": recon.get("opinions", 0),
            "findings": recon.get("findings", 0),
            "recs": recon.get("recs", 0),
            "elapsed_s": 0.0,
            "error": recon.get("error"),
        }

    if db_path.exists():
        db_path.unlink()

    spec = get_year_spec(year)
    files = [f for f in (spec["vol1"], spec["vol2"]) if f]

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_PATH.read_text())

    error_msg: str | None = None
    report: dict = {
        "year": year,
        "era": spec["era"],
        "standard": spec["standard"],
        "sections_v1": {},
        "sections_v2": {},
    }

    try:
        with extract_nga_pdfs(files) as pdfs:
            registry = EntityRegistry(conn)

            if spec["vol1"]:
                v1_label = "vol_i_a" if spec["era"] == "era_b" else ("full" if year == 2001 else "highlights" if year < 2001 else "vol_i")
                u, sc = ("million_pesos", 1000000) if year == 2001 else ("highlights", 1000000000) if year < 2001 else ("thousand_pesos", 1000)
                _record_source(conn, year, v1_label, pdfs[spec["vol1"]], spec["vol1"], spec["standard"], u, sc)
            if spec["vol2"]:
                v2_label = "vol_i_b" if spec["era"] == "era_b" else "vol_ii"
                _record_source(conn, year, v2_label, pdfs[spec["vol2"]], spec["vol2"], spec["standard"], "thousand_pesos", 1000)
            conn.commit()

            if spec["era"] == "era_c":
                if year == 2001:
                    fs_res = parse_legacy_2001(pdfs[spec["vol1"]]["path"], year, conn, registry)
                else:
                    fs_res = parse_legacy_1997_2000(pdfs[spec["vol1"]]["path"], year, conn, registry)
                report["fs"] = fs_res
                report["agencies_schedules"] = {}
                report["vol1_audit"] = {}
            else:
                v2_path = pdfs[spec["vol2"]]["path"]
                v1_path = pdfs[spec["vol1"]]["path"]

                v2_sec = detect_vol2_sections(v2_path, year)
                v1_sec = detect_vol1_sections(v1_path, year)
                report["sections_v2"] = {
                    k: v for k, v in v2_sec.items() if k not in ("schedule_blocks",)
                }
                report["sections_v1"] = v1_sec

                # Parse Volume II Financial Statements & Agency Schedules
                fs_res = parse_vol2_financial_statements(v2_path, year, conn, registry, sections=v2_sec)
                ag_res = parse_vol2_agencies_and_schedules(v2_path, year, conn, registry, sections=v2_sec)

                # In NGAS 2006-2013 some opinions/findings live in Vol I-A, parsed gracefully via v1_sec
                v1_res = parse_vol1_audit(v1_path, year, conn, registry, sections=v1_sec)

                report["fs"] = fs_res
                report["agencies_schedules"] = ag_res
                report["vol1_audit"] = v1_res
    except Exception:
        error_msg = traceback.format_exc(limit=5)
        report["error"] = error_msg

    # Collect database row counts + headline diffs for compact table & recon file
    depts = conn.execute("SELECT COUNT(*) FROM nga_dept_financial_summary WHERE fiscal_year = ?", (year,)).fetchone()[0]
    fs_lines = conn.execute("SELECT COUNT(*) FROM nga_dept_fs_lines WHERE fiscal_year = ?", (year,)).fetchone()[0]
    saaodb_rows = conn.execute("SELECT COUNT(*) FROM nga_agency_saaodb WHERE fiscal_year = ?", (year,)).fetchone()[0]
    sched_rows = conn.execute("SELECT COUNT(*) FROM nga_agency_schedules WHERE fiscal_year = ?", (year,)).fetchone()[0]
    opinions = conn.execute("SELECT COUNT(*) FROM nga_audit_opinions WHERE fiscal_year = ?", (year,)).fetchone()[0]
    findings = conn.execute("SELECT COUNT(*) FROM nga_audit_findings WHERE fiscal_year = ?", (year,)).fetchone()[0]
    recs = conn.execute("SELECT COUNT(*) FROM nga_prior_year_recs WHERE fiscal_year = ?", (year,)).fetchone()[0]

    assets_diff = report.get("fs", {}).get("reconciliation", {}).get("total_assets_php", {}).get("diff_pct")
    saaodb_diff = report.get("agencies_schedules", {}).get("saaodb", {}).get("reconciliation", {}).get("allotments_total", {}).get("dept_diff_pct")

    elapsed = round(time.perf_counter() - t0, 2)
    summary = {
        "year": year,
        "cached": False,
        "standard": spec["standard"],
        "depts": depts,
        "fs_lines": fs_lines,
        "assets_diff_pct": assets_diff,
        "saaodb_rows": saaodb_rows,
        "saaodb_diff_pct": saaodb_diff,
        "sched_rows": sched_rows,
        "opinions": opinions,
        "findings": findings,
        "recs": recs,
        "elapsed_s": elapsed,
        "error": error_msg,
    }
    report.update(summary)
    recon_path.write_text(json.dumps(report, indent=2, default=str))
    conn.close()
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Process COA NGA AFR years in parallel.")
    parser.add_argument("--years", default="1997-2025", help="Year range or comma list (e.g. 2014-2025)")
    parser.add_argument("--workers", type=int, default=8, help="Number of worker processes")
    parser.add_argument("--force", action="store_true", help="Reprocess even if cached")
    args = parser.parse_args()

    years = _parse_years_arg(args.years)
    print(f"Processing {len(years)} NGA years with {args.workers} workers: {years}")
    results: list[dict] = []

    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(process_single_year, y, args.force): y for y in years}
        for fut in as_completed(futs):
            y = futs[fut]
            try:
                res = fut.result()
                results.append(res)
                status = "ERR" if res.get("error") else ("CACHED" if res.get("cached") else f"{res['elapsed_s']}s")
                print(f"  [{y}] done ({status}): depts={res['depts']} fs={res['fs_lines']} saaodb={res['saaodb_rows']} sched={res['sched_rows']} op={res['opinions']} find={res['findings']} recs={res['recs']}", flush=True)
            except Exception as e:
                print(f"  [{y}] CRASHED: {e}", flush=True)
                results.append({"year": y, "error": str(e)})

    results.sort(key=lambda r: r.get("year", 0), reverse=True)
    print("\n" + "=" * 116)
    print(f"{'Year':>4} {'Std':<8} {'Depts':>5} {'FS_Ln':>7} {'AstDiff%':>9} {'SAAODB':>6} {'AllotD%':>8} {'Sched':>6} {'Opin':>5} {'Find':>5} {'Recs':>5} {'Time':>6} Status")
    print("-" * 116)
    for r in results:
        ad = f"{r['assets_diff_pct']:.3f}%" if r.get("assets_diff_pct") is not None else "n/a"
        sd = f"{r['saaodb_diff_pct']:.3f}%" if r.get("saaodb_diff_pct") is not None else "n/a"
        st = "ERROR" if r.get("error") else "OK"
        print(
            f"{r.get('year',0):>4} {str(r.get('standard','')):<8} {r.get('depts',0):>5} {r.get('fs_lines',0):>7} "
            f"{ad:>9} {r.get('saaodb_rows',0):>6} {sd:>8} {r.get('sched_rows',0):>6} "
            f"{r.get('opinions',0):>5} {r.get('findings',0):>5} {r.get('recs',0):>5} {r.get('elapsed_s',0):>5.1f}s {st}"
        )
        if r.get("error"):
            print(f"   ERROR in {r['year']}: {r['error']}")


if __name__ == "__main__":
    main()

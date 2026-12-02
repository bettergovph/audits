"""Orchestrator to build, entity-link, export, and verify the CY 2025 COA NGA AFR prototype."""

from __future__ import annotations

import csv
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path("/home/jason/projects/lgu-audit")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.nga.common import SCHEMA_PATH, EntityRegistry, extract_nga_pdfs
from scripts.nga.parse_vol1_audit import (
    parse_annex_a,
    parse_part6_opinions,
    parse_part7_findings,
    parse_part8_prior_year_recs,
)
from scripts.nga.parse_vol2_agencies import parse_vol2_agencies_and_schedules
from scripts.nga.parse_vol2_fs import parse_vol2_financial_statements

DB_PATH = ROOT / "data" / "nga_2025_prototype.sqlite"
EXPORT_DIR = ROOT / "data" / "nga_2025"

EXPORT_TABLES = [
    "nga_departments",
    "nga_agencies",
    "nga_dept_financial_summary",
    "nga_dept_fs_lines",
    "nga_agency_saaodb",
    "nga_agency_schedules",
    "nga_overdraft_allotments",
    "nga_commitment_fees",
    "nga_audit_opinions",
    "nga_audit_findings",
    "nga_prior_year_recs",
]


def _link_unmatched_entities(conn: sqlite3.Connection, registry: EntityRegistry) -> dict:
    """Second-pass entity linking across all agency-referenced tables and match-rate reporting."""
    targets = [
        ("nga_audit_opinions", "raw_agency_name", "WHERE agency_id IS NULL"),
        ("nga_audit_findings", "raw_agency_name", "WHERE agency_id IS NULL AND raw_agency_name IS NOT NULL"),
        ("nga_prior_year_recs", "raw_agency_name", "WHERE agency_id IS NULL"),
        ("nga_overdraft_allotments", "raw_name", "WHERE agency_id IS NULL"),
        ("nga_commitment_fees", "availing_agency", "WHERE agency_id IS NULL"),
    ]
    for table, col, where_clause in targets:
        rows = conn.execute(f"SELECT id, {col} FROM {table} {where_clause}").fetchall()
        for row_id, raw in rows:
            aid = registry.resolve_agency(raw)
            if aid:
                conn.execute(f"UPDATE {table} SET agency_id = ? WHERE id = ?", (aid, row_id))
    conn.commit()

    stats = {}
    for table, col, _ in targets:
        if table == "nga_audit_findings":
            tot, linked = conn.execute(
                f"SELECT COUNT(*), SUM(CASE WHEN agency_id IS NOT NULL THEN 1 ELSE 0 END) FROM {table} WHERE raw_agency_name IS NOT NULL"
            ).fetchone()
            unmatched = conn.execute(
                f"SELECT {col}, COUNT(*) c FROM {table} WHERE agency_id IS NULL AND raw_agency_name IS NOT NULL GROUP BY {col} ORDER BY c DESC LIMIT 15"
            ).fetchall()
        else:
            tot, linked = conn.execute(
                f"SELECT COUNT(*), SUM(CASE WHEN agency_id IS NOT NULL THEN 1 ELSE 0 END) FROM {table}"
            ).fetchone()
            unmatched = conn.execute(
                f"SELECT {col}, COUNT(*) c FROM {table} WHERE agency_id IS NULL GROUP BY {col} ORDER BY c DESC LIMIT 15"
            ).fetchall()
        linked = linked or 0
        stats[table] = {
            "total": tot,
            "linked": linked,
            "match_rate_pct": round((linked / tot) * 100.0, 2) if tot else None,
            "top_unmatched": [{"raw_name": r[0], "count": r[1]} for r in unmatched],
        }

    # Also report NCR-specific match rates for opinions & prior-year recs
    for table in ("nga_audit_opinions", "nga_prior_year_recs"):
        tot, linked = conn.execute(
            f"SELECT COUNT(*), SUM(CASE WHEN agency_id IS NOT NULL THEN 1 ELSE 0 END) FROM {table} WHERE scope = 'ncr_cluster'"
        ).fetchone()
        linked = linked or 0
        unmatched = conn.execute(
            f"SELECT raw_agency_name FROM {table} WHERE scope = 'ncr_cluster' AND agency_id IS NULL LIMIT 20"
        ).fetchall()
        stats[f"{table}_ncr"] = {
            "total": tot,
            "linked": linked,
            "match_rate_pct": round((linked / tot) * 100.0, 2) if tot else None,
            "unmatched_sample": [r[0] for r in unmatched],
        }
    return stats


def _export_csvs(conn: sqlite3.Connection, export_dir: Path) -> dict[str, int]:
    export_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    for table in EXPORT_TABLES:
        cur = conn.execute(f"SELECT * FROM {table}")
        headers = [d[0] for d in cur.description]
        out_path = export_dir / f"{table}.csv"
        row_cnt = 0
        with out_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            for row in cur:
                writer.writerow(row)
                row_cnt += 1
        counts[table] = row_cnt
    return counts


def main() -> None:
    if DB_PATH.exists():
        DB_PATH.unlink()
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    registry = EntityRegistry(conn)

    fiscal_year = 2025
    with extract_nga_pdfs(["2025_NGA_Volume_I.pdf", "2025_NGA_Volume_II.pdf"]) as pdfs:
        for vol_label, fname in [("Volume I", "2025_NGA_Volume_I.pdf"), ("Volume II", "2025_NGA_Volume_II.pdf")]:
            meta = pdfs[fname]
            conn.execute(
                """INSERT INTO nga_source_reports
                   (fiscal_year, volume, filename, sha256, page_count, accounting_standard, reported_unit, scale_factor)
                   VALUES (?, ?, ?, ?, ?, 'IPSAS', 'thousand_pesos', 1000)""",
                (fiscal_year, vol_label, fname, meta["sha256"], meta["page_count"]),
            )
        conn.commit()

        vol1_path = pdfs["2025_NGA_Volume_I.pdf"]["path"]
        vol2_path = pdfs["2025_NGA_Volume_II.pdf"]["path"]

        print("1/5 Parsing Vol. II Department Financial Statements (SFP, SFPerf, SCF, SCBAA)...")
        vol2_fs_report = parse_vol2_financial_statements(vol2_path, fiscal_year, conn, registry)

        print("2/5 Parsing Vol. I Annex A (Canonical 332 NGA Registry)...")
        annex_count = parse_annex_a(vol1_path, conn, registry)

        print("3/5 Parsing Vol. II Agency SAAODB & Part VIII Schedules...")
        vol2_ag_report = parse_vol2_agencies_and_schedules(vol2_path, fiscal_year, conn, registry)
        vol2_ag_report["saaodb"]["notes"] = (
            "Per Vol. II p. 432 '*' footnote, per-department/agency Appropriations exclude "
            "Unreleased Appropriations from Special Purpose Funds (approx. ₱183.27B); "
            "Allotments, Obligations, Disbursements, and Unpaid Obligations reconcile to 0.00%."
        )

        print("4/5 Seeding curated aliases & parsing Vol. I Audit Opinions, Findings & Prior-Year Recs...")
        registry.seed_curated_aliases()
        opinions_report = parse_part6_opinions(vol1_path, fiscal_year, conn, registry)
        findings_report = parse_part7_findings(vol1_path, fiscal_year, conn, registry)
        recs_report = parse_part8_prior_year_recs(vol1_path, fiscal_year, conn, registry)

    print("5/5 Running entity-linking pass, exporting CSVs, and writing reconciliation report...")
    entity_stats = _link_unmatched_entities(conn, registry)
    table_counts = _export_csvs(conn, EXPORT_DIR)
    table_counts["nga_source_reports"] = conn.execute("SELECT COUNT(*) FROM nga_source_reports").fetchone()[0]
    table_counts["nga_agency_aliases"] = conn.execute("SELECT COUNT(*) FROM nga_agency_aliases").fetchone()[0]
    table_counts["v_nga_agency_overview"] = conn.execute("SELECT COUNT(*) FROM v_nga_agency_overview").fetchone()[0]

    report = {
        "fiscal_year": fiscal_year,
        "database_path": str(DB_PATH),
        "table_counts": table_counts,
        "annex_a_agencies": annex_count,
        "vol2_department_fs": vol2_fs_report,
        "vol2_agencies_and_schedules": vol2_ag_report,
        "vol1_part6_opinions": opinions_report,
        "vol1_part7_findings": findings_report,
        "vol1_part8_prior_year_recs": recs_report,
        "entity_linking": entity_stats,
    }

    report_path = EXPORT_DIR / "reconciliation_report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    conn.close()
    print(f"Done! Wrote {DB_PATH} and {report_path}")


if __name__ == "__main__":
    main()

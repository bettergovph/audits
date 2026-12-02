#!/usr/bin/env python3
"""
Export all Phase 2 normalized tables from SQLite (`data/lgu_financials.sqlite`) to CSVs
and run comprehensive 24-year (CY 2002-2025) verification queries.

Exports:
  - data/lgus_enriched.csv
  - data/lgu_financial_profiles.csv (2002-2025)
  - data/lgu_historical_line_items.csv (2002-2007)
  - data/barangay_financial_profiles.csv (2010-2025)
  - data/lgu_audit_opinions.csv (2008-2010, 2012, 2018-2025)

Writes verification summary JSON to `data/verification_summary.json`.
"""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from pathlib import Path


def export_query_to_csv(conn: sqlite3.Connection, sql: str, out_path: Path) -> int:
    cur = conn.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = cur.fetchall()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        w.writerows(rows)
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Phase 2 CSVs and verify SQLite warehouse")
    parser.add_argument("--db", default="data/lgu_financials.sqlite")
    parser.add_argument("--outdir", default="data")
    args = parser.parse_args()

    outdir = Path(args.outdir)
    conn = sqlite3.connect(args.db)

    # Export 5 master CSVs
    exports = {}
    exports["lgus_enriched.csv"] = export_query_to_csv(
        conn,
        """
        SELECT lgu_id, lgu_type, province_name, canonical_name, current_region_code,
               psgc_code, psgc_correspondence_code, income_class, city_class, island_group,
               pop_2015, pop_2020, pop_2024, notes
        FROM lgus
        ORDER BY lgu_type, current_region_code, province_name, canonical_name
        """,
        outdir / "lgus_enriched.csv",
    )
    exports["lgu_financial_profiles.csv"] = export_query_to_csv(
        conn,
        """
        SELECT fp.profile_id, fp.fiscal_year, fp.lgu_id, l.lgu_type, l.canonical_name,
               l.psgc_code, fp.reported_region_code, fp.canonical_region_code,
               fp.province_name, fp.raw_lgu_name, fp.accounting_standard, fp.reported_unit,
               fp.scale_factor, fp.revenue_includes_transfers, fp.has_submitted_fs,
               fp.assets_php, fp.liabilities_php, fp.equity_php, fp.revenue_php, fp.expenses_php,
               fp.net_financial_assistance_subsidy_php, fp.net_other_non_operating_income_php,
               fp.surplus_deficit_php, fp.cash_beginning_php, fp.net_cash_flow_php, fp.cash_ending_php,
               fp.equity_check_diff_php, fp.surplus_check_diff_php, fp.cash_check_diff_php,
               fp.source_file, fp.source_page
        FROM lgu_financial_profiles fp
        JOIN lgus l ON l.lgu_id = fp.lgu_id
        ORDER BY fp.fiscal_year, l.lgu_type, fp.canonical_region_code, fp.province_name, l.canonical_name
        """,
        outdir / "lgu_financial_profiles.csv",
    )
    exports["lgu_historical_line_items.csv"] = export_query_to_csv(
        conn,
        """
        SELECT h.*, l.lgu_type, l.canonical_name, l.province_name, l.current_region_code, l.psgc_code
        FROM lgu_historical_line_items h
        JOIN lgus l ON l.lgu_id = h.lgu_id
        ORDER BY h.fiscal_year, l.lgu_type, l.canonical_name
        """,
        outdir / "lgu_historical_line_items.csv",
    )
    exports["barangay_financial_profiles.csv"] = export_query_to_csv(
        conn,
        """
        SELECT bp.*, l.psgc_code
        FROM barangay_financial_profiles bp
        LEFT JOIN lgus l ON l.lgu_id = bp.lgu_id
        ORDER BY bp.fiscal_year, bp.canonical_region_code, bp.province_name, bp.raw_lgu_name
        """,
        outdir / "barangay_financial_profiles.csv",
    )
    exports["lgu_audit_opinions.csv"] = export_query_to_csv(
        conn,
        """
        SELECT ao.opinion_id, ao.fiscal_year, ao.lgu_id, ao.lgu_type, l.canonical_name,
               l.psgc_code, ao.reported_region_code, ao.canonical_region_code,
               ao.province_name, ao.raw_lgu_name, ao.audit_opinion, ao.raw_opinion,
               ao.source_file, ao.source_page
        FROM lgu_audit_opinions ao
        JOIN lgus l ON l.lgu_id = ao.lgu_id
        ORDER BY ao.fiscal_year, ao.canonical_region_code, ao.lgu_type, l.canonical_name
        """,
        outdir / "lgu_audit_opinions.csv",
    )
    exports["lgu_audit_findings.csv"] = export_query_to_csv(
        conn,
        """
        SELECT af.finding_id, af.fiscal_year, af.lgu_id, af.lgu_type, l.canonical_name,
               l.province_name, l.psgc_code, af.canonical_region_code, af.audit_opinion,
               af.finding_order, af.category, af.finding_text, af.amount_mentioned_php,
               af.source_file, af.source_page
        FROM lgu_audit_findings af
        JOIN lgus l ON l.lgu_id = af.lgu_id
        ORDER BY af.fiscal_year, af.canonical_region_code, af.lgu_type, l.canonical_name, af.finding_order
        """,
        outdir / "lgu_audit_findings.csv",
    )

    # Verification queries
    conn.row_factory = sqlite3.Row

    # 1. Row counts per fiscal_year and lgu_type
    coverage = []
    for fy in range(2002, 2026):
        row_counts = dict(conn.execute(
            "SELECT lgu_type, COUNT(*) FROM lgu_financial_profiles WHERE fiscal_year=? GROUP BY lgu_type", (fy,)
        ).fetchall())
        brgy_cnt = conn.execute(
            "SELECT COUNT(*) FROM barangay_financial_profiles WHERE fiscal_year=?", (fy,)
        ).fetchone()[0]
        hist_cnt = conn.execute(
            "SELECT COUNT(*) FROM lgu_historical_line_items WHERE fiscal_year=?", (fy,)
        ).fetchone()[0]
        op_cnt = conn.execute(
            "SELECT COUNT(*) FROM lgu_audit_opinions WHERE fiscal_year=?", (fy,)
        ).fetchone()[0]
        find_cnt = conn.execute(
            "SELECT COUNT(*) FROM lgu_audit_findings WHERE fiscal_year=?", (fy,)
        ).fetchone()[0]
        coverage.append({
            "fiscal_year": fy,
            "provinces": row_counts.get("province", 0),
            "cities": row_counts.get("city", 0),
            "municipalities": row_counts.get("municipality", 0),
            "other_lgu_types": sum(v for k, v in row_counts.items() if k not in ("province", "city", "municipality")),
            "barangay_aggregates": brgy_cnt,
            "historical_line_items": hist_cnt,
            "audit_opinions": op_cnt,
            "audit_findings": find_cnt,
        })

    # 2. v_regional_yoy_financials spot check (NCR cities, R04A provinces, R07 municipalities across sample years)
    yoy_spot = {}
    for region, ltype in [("NCR", "city"), ("R04A", "province"), ("R07", "municipality")]:
        rows = [dict(r) for r in conn.execute(
            """
            SELECT fiscal_year, region_code, lgu_type, accounting_standard, lgu_count,
                   ROUND(total_assets_php / 1e9, 2) AS assets_b,
                   ROUND(total_revenue_php / 1e9, 2) AS rev_b
            FROM v_regional_yoy_financials
            WHERE region_code=? AND lgu_type=? AND fiscal_year IN (2002, 2008, 2015, 2020, 2024, 2025)
            ORDER BY fiscal_year
            """,
            (region, ltype),
        ).fetchall()]
        yoy_spot[f"{region}_{ltype}"] = rows

    # 3. v_lgu_per_capita_financials sample (top 5 & bottom 5 by assets_per_capita_php in FY 2024 cities/municipalities with reference_population > 0)
    top_pc = [dict(r) for r in conn.execute(
        """
        SELECT fiscal_year, canonical_name, province_name, lgu_type, income_class, city_class,
               reference_population, ROUND(assets_per_capita_php, 2) AS assets_pc, ROUND(revenue_per_capita_php, 2) AS rev_pc
        FROM v_lgu_per_capita_financials
        WHERE fiscal_year=2024 AND lgu_type IN ('city', 'municipality') AND reference_population >= 1000
          AND assets_per_capita_php IS NOT NULL
        ORDER BY assets_per_capita_php DESC LIMIT 5
        """
    ).fetchall()]
    bot_pc = [dict(r) for r in conn.execute(
        """
        SELECT fiscal_year, canonical_name, province_name, lgu_type, income_class, city_class,
               reference_population, ROUND(assets_per_capita_php, 2) AS assets_pc, ROUND(revenue_per_capita_php, 2) AS rev_pc
        FROM v_lgu_per_capita_financials
        WHERE fiscal_year=2024 AND lgu_type IN ('city', 'municipality') AND reference_population >= 1000
          AND assets_per_capita_php > 0
        ORDER BY assets_per_capita_php ASC LIMIT 5
        """
    ).fetchall()]
    lgu_yoy_view_count = conn.execute("SELECT COUNT(*) FROM v_lgu_yoy_financials").fetchone()[0]

    # 4. lgu_audit_opinions breakdown by year & opinion
    op_breakdown = []
    for fy_row in conn.execute("SELECT DISTINCT fiscal_year FROM lgu_audit_opinions ORDER BY fiscal_year"):
        fy = fy_row[0]
        ops = dict(conn.execute(
            "SELECT audit_opinion, COUNT(*) FROM lgu_audit_opinions WHERE fiscal_year=? GROUP BY audit_opinion",
            (fy,),
        ).fetchall())
        op_breakdown.append({
            "fiscal_year": fy,
            "total": sum(ops.values()),
            "Unmodified": ops.get("Unmodified", 0),
            "Qualified": ops.get("Qualified", 0),
            "Adverse": ops.get("Adverse", 0),
            "Disclaimer": ops.get("Disclaimer", 0),
            "Not Audited": ops.get("Not Audited", 0),
        })

    summary = {
        "csv_exports": exports,
        "v_lgu_yoy_financials_count": lgu_yoy_view_count,
        "coverage_by_year": coverage,
        "yoy_spot_check": yoy_spot,
        "per_capita_2024_top5": top_pc,
        "per_capita_2024_bottom5": bot_pc,
        "audit_opinions_by_year": op_breakdown,
    }
    (outdir / "verification_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    conn.close()
    print("CSV Exports:", json.dumps(exports, indent=2))
    print("Audit Opinions by Year:")
    for o in op_breakdown:
        print(" ", o)
    print("Per Capita 2024 Top 5:", top_pc)
    print("Per Capita 2024 Bottom 5:", bot_pc)


if __name__ == "__main__":
    main()

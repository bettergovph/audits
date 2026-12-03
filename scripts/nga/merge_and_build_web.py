"""Merge all per-year SQLite DBs (1997-2025) into data/nga_financials.sqlite,
export consolidated multi-year CSVs into data/nga_all/, and generate web JSON
bundles in web/public/data/nga/years/{year}.json and web/public/data/nga/overview.json.
"""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.nga.common import SCHEMA_PATH, EntityRegistry
from scripts.remediate_nga_qa import apply_all_remediations

YEARS_DIR = ROOT / "data" / "nga_years"
OUT_DB = ROOT / "data" / "nga_financials.sqlite"
CSV_DIR = ROOT / "data" / "nga_all"
WEB_NGA_DIR = ROOT / "web" / "public" / "data" / "nga"
RECON_2025_PATH = ROOT / "data" / "nga_2025" / "reconciliation_report.json"

KEY_SFP_LINES = {
    "Cash",
    "Cash and Cash Equivalents",
    "Investments",
    "Receivables",
    "Inventories",
    "Other Current Assets",
    "Total Current Assets",
    "Long-term Investments",
    "Investment Property",
    "Property, Plant and Equipment",
    "Total Property, Plant and Equipment",
    "Biological Assets",
    "Intangible Assets",
    "Other Non-Current Assets",
    "Total Non-Current Assets",
    "Total Other Assets",
    "TOTAL ASSETS",
    "Total Assets",
    "TOTAL ASSET",
    "Financial Liabilities",
    "Inter-Agency Payables",
    "Intra-Agency Payables",
    "Trust Liabilities",
    "Deferred Credits/Unearned Income",
    "Provisions",
    "Other Payables",
    "Total Current Liabilities",
    "Total Non-Current Liabilities",
    "Total Long Term Liabilities",
    "TOTAL LIABILITIES",
    "Total Liabilities",
    "NET ASSETS (Total Assets less Total Liabilities)",
    "NET ASSETS/EQUITY",
    "Accumulated Surplus/(Deficit)",
    "Total Net Assets/Equity",
    "TOTAL GOVERNMENT EQUITY",
    "TOTAL EQUITY",
    "Total Residual Equity",
    "TOTAL LIABILITIES AND EQUITY",
    "TOTAL LIABILITIES AND RESIDUAL EQUITY",
}

KEY_SFPERF_LINES = {
    "Total Tax Revenue",
    "Total Service and Business Income",
    "Total Shares, Grants and Donations",
    "Total Gains",
    "Total Revenue",
    "TOTAL INCOME",
    "TOTAL INCOME/REVENUE",
    "Add:Re : Revenue",
    "Total Personnel Services",
    "Total Maintenance and Other Operating Expenses",
    "Total Financial Expenses",
    "Total Direct Costs",
    "Total Non-Cash Expenses",
    "Total Current Operating Expenses",
    "TOTAL EXPENSES",
    "Less: Obligations Incurred during the Year",
    "Surplus (Deficit) from Current Operations",
    "Total Assistance/Subsidy",
    "Net Financial Assistance/Subsidy",
    "Total Non-Operating Income/(Losses)",
    "Surplus (Deficit) for the Period",
    "EXCESS OF INCOME OVER EXPENSES",
}

KEY_SCF_LINES = {
    "Receipt of Notice of Cash Allocation",
    "Collection of Income/Revenues",
    "Total Cash Inflows",
    "Total Cash Outflows",
    "Net Cash Provided by (Used in) Operating Activities",
    "Net Cash Provided by (Used in) Investing Activities",
    "Net Cash Provided by (Used in) Financing Activities",
    "Increase (Decrease) in Cash and Cash Equivalents",
    "Cash and Cash Equivalents, Beginning",
    "Cash and Cash Equivalents, January 1",
    "Effects of Exchange Rate Changes on Cash and Cash Equivalents",
    "Cash and Cash Equivalents, Ending",
    "Cash and Cash Equivalents, December 31",
    "Cash and Cash Equivalents, End of Year",
}

ALL_TABLES = [
    "nga_source_reports",
    "nga_departments",
    "nga_agencies",
    "nga_agency_aliases",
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


def merge_year_databases(years: list[int]) -> sqlite3.Connection:
    """Merge per-year SQLite files (descending year order) into consolidated DB."""
    if OUT_DB.exists():
        OUT_DB.unlink()
    OUT_DB.parent.mkdir(parents=True, exist_ok=True)

    dst = sqlite3.connect(OUT_DB)
    dst.row_factory = sqlite3.Row
    dst.executescript(SCHEMA_PATH.read_text())
    unified = EntityRegistry(dst)

    summary_cols = [
        "total_assets_php", "current_assets_php", "non_current_assets_php",
        "total_liabilities_php", "current_liabilities_php", "non_current_liabilities_php",
        "net_assets_equity_php",
        "total_revenue_php", "total_operating_expenses_php", "surplus_current_ops_php",
        "net_assistance_subsidy_php", "surplus_deficit_php",
        "net_cash_operating_php", "net_cash_investing_php", "net_cash_financing_php", "cash_ending_php",
    ]

    for y in years:
        src_path = YEARS_DIR / f"{y}.sqlite"
        if not src_path.exists():
            continue
        src = sqlite3.connect(src_path)
        src.row_factory = sqlite3.Row

        # 1. Source reports
        for r in src.execute("SELECT * FROM nga_source_reports"):
            dst.execute(
                """INSERT OR IGNORE INTO nga_source_reports
                   (fiscal_year, volume, filename, sha256, page_count, accounting_standard, reported_unit, scale_factor)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (r["fiscal_year"], r["volume"], r["filename"], r["sha256"], r["page_count"],
                 r["accounting_standard"], r["reported_unit"], r["scale_factor"]),
            )

        # 2. Departments mapping
        dept_map: dict[int, int] = {}
        for r in src.execute("SELECT * FROM nga_departments"):
            new_did = unified.get_or_create_department(r["canonical_name"])
            dept_map[r["id"]] = new_did

        # 3. Agencies mapping
        ag_map: dict[int, int] = {}
        for r in src.execute("SELECT * FROM nga_agencies"):
            new_did = dept_map[r["department_id"]]
            new_aid = unified.get_or_create_agency(
                new_did,
                r["canonical_name"],
                acronym=r["acronym"],
                agency_type=r["agency_type"],
                region=r["region"],
                office_address=r["office_address"],
                source="merge",
            )
            ag_map[r["id"]] = new_aid

        # 4. Agency aliases
        for r in src.execute("SELECT * FROM nga_agency_aliases"):
            new_aid = ag_map.get(r["agency_id"])
            if new_aid:
                dst.execute(
                    "INSERT OR IGNORE INTO nga_agency_aliases (agency_id, raw_name, source) VALUES (?, ?, ?)",
                    (new_aid, r["raw_name"], r["source"]),
                )

        # 5. Dept FS lines
        fs_rows = src.execute("SELECT * FROM nga_dept_fs_lines").fetchall()
        dst.executemany(
            """INSERT INTO nga_dept_fs_lines
               (fiscal_year, statement_type, department_id, raw_dept_name, line_order, section, line_item, is_total,
                amount_php, budget_original_php, budget_final_php, actual_php, diff_php, source_page)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    r["fiscal_year"], r["statement_type"],
                    dept_map.get(r["department_id"]) if r["department_id"] is not None else None,
                    r["raw_dept_name"], r["line_order"], r["section"], r["line_item"], r["is_total"],
                    r["amount_php"], r["budget_original_php"], r["budget_final_php"],
                    r["actual_php"], r["diff_php"], r["source_page"],
                )
                for r in fs_rows
            ],
        )

        # 6. Dept financial summary (deduplicate/merge cleanly if two raw dept variants map to same canonical dept_id)
        seen_summary: dict[int | None, dict] = {}
        for r in src.execute("SELECT * FROM nga_dept_financial_summary"):
            ndid = dept_map.get(r["department_id"]) if r["department_id"] is not None else None
            d = dict(r)
            d["department_id"] = ndid
            if ndid not in seen_summary:
                seen_summary[ndid] = d
            else:
                prev = seen_summary[ndid]
                for c in summary_cols:
                    if prev[c] is None and d[c] is not None:
                        prev[c] = d[c]
        for ndid, d in seen_summary.items():
            dst.execute(
                f"""INSERT INTO nga_dept_financial_summary
                    (fiscal_year, department_id, raw_dept_name, {", ".join(summary_cols)})
                    VALUES (?, ?, ?, {", ".join("?" for _ in summary_cols)})""",
                [d["fiscal_year"], ndid, d["raw_dept_name"], *[d[c] for c in summary_cols]],
            )

        # 7. Agency SAAODB
        saa_cols = [
            "fiscal_year", "department_id", "agency_id", "row_level", "raw_dept_name", "raw_name",
            "appropriations_ps_php", "appropriations_mooe_php", "appropriations_finex_php", "appropriations_co_php", "appropriations_total_php",
            "allotments_ps_php", "allotments_mooe_php", "allotments_finex_php", "allotments_co_php", "allotments_total_php",
            "unreleased_appropriations_total_php", "obligations_covered_total_php", "obligations_overdraft_total_php",
            "obligations_total_php", "unobligated_allotments_total_php", "disbursements_total_php", "unpaid_obligations_total_php",
            "obligation_rate_pct", "disbursement_rate_pct", "source_page",
        ]
        saa_rows = src.execute("SELECT * FROM nga_agency_saaodb").fetchall()
        dst.executemany(
            f"INSERT INTO nga_agency_saaodb ({', '.join(saa_cols)}) VALUES ({', '.join('?' for _ in saa_cols)})",
            [
                tuple(
                    dept_map.get(r[c]) if c == "department_id" and r[c] is not None
                    else ag_map.get(r[c]) if c == "agency_id" and r[c] is not None
                    else r[c]
                    for c in saa_cols
                )
                for r in saa_rows
            ],
        )

        # 8. Agency Schedules
        sch_cols = [
            "fiscal_year", "department_id", "agency_id", "row_level", "raw_dept_name", "raw_name",
            "cash_total_php", "cash_on_hand_php", "cash_bank_local_php", "cash_bank_foreign_php", "cash_treasury_php", "cash_equivalents_php",
            "receivables_net_total_php", "receivables_loans_php", "receivables_lease_php", "receivables_inter_agency_php", "receivables_intra_agency_php", "receivables_other_php",
            "disallowances_charges_php",
            "advances_total_php", "advances_operating_php", "advances_payroll_php", "advances_sdo_php", "advances_officers_php",
            "ppe_total_php", "ppe_land_php", "ppe_infra_php", "ppe_buildings_php", "ppe_machinery_php", "ppe_transport_php", "ppe_cip_php",
            "financial_liabilities_total_php", "payables_php", "bills_bonds_loans_php", "tax_refunds_payable_php",
            "trust_liabilities_total_php",
            "revenue_total_php", "revenue_tax_php", "revenue_service_php", "revenue_business_php", "revenue_grants_php", "revenue_gains_php",
            "expenses_total_php", "expenses_ps_php", "expenses_mooe_php", "expenses_finex_php", "expenses_direct_php", "expenses_non_cash_php",
        ]
        sch_rows = src.execute("SELECT * FROM nga_agency_schedules").fetchall()
        dst.executemany(
            f"INSERT INTO nga_agency_schedules ({', '.join(sch_cols)}) VALUES ({', '.join('?' for _ in sch_cols)})",
            [
                tuple(
                    dept_map.get(r[c]) if c == "department_id" and r[c] is not None
                    else ag_map.get(r[c]) if c == "agency_id" and r[c] is not None
                    else r[c]
                    for c in sch_cols
                )
                for r in sch_rows
            ],
        )

        # 9. Overdraft allotments
        ov_rows = src.execute("SELECT * FROM nga_overdraft_allotments").fetchall()
        dst.executemany(
            """INSERT INTO nga_overdraft_allotments
               (fiscal_year, department_id, agency_id, raw_dept_name, raw_name, act_code, ps_php, mooe_php, finex_php, co_php, total_php, source_page)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    r["fiscal_year"],
                    dept_map.get(r["department_id"]) if r["department_id"] is not None else None,
                    ag_map.get(r["agency_id"]) if r["agency_id"] is not None else None,
                    r["raw_dept_name"], r["raw_name"], r["act_code"],
                    r["ps_php"], r["mooe_php"], r["finex_php"], r["co_php"], r["total_php"], r["source_page"],
                )
                for r in ov_rows
            ],
        )

        # 10. Commitment fees
        cf_rows = src.execute("SELECT * FROM nga_commitment_fees").fetchall()
        dst.executemany(
            """INSERT INTO nga_commitment_fees
               (fiscal_year, section, creditor, availing_agency, agency_id, project, loan_account, amount_php, source_page)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    r["fiscal_year"], r["section"], r["creditor"], r["availing_agency"],
                    ag_map.get(r["agency_id"]) if r["agency_id"] is not None else None,
                    r["project"], r["loan_account"], r["amount_php"], r["source_page"],
                )
                for r in cf_rows
            ],
        )

        # 11. Audit opinions
        op_rows = src.execute("SELECT * FROM nga_audit_opinions").fetchall()
        dst.executemany(
            """INSERT INTO nga_audit_opinions
               (fiscal_year, scope, cluster_or_region, raw_agency_name, acronym, agency_id, opinion, reasons_text, reasons_count, source_page)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    r["fiscal_year"], r["scope"], r["cluster_or_region"], r["raw_agency_name"], r["acronym"],
                    ag_map.get(r["agency_id"]) if r["agency_id"] is not None else None,
                    r["opinion"], r["reasons_text"], r["reasons_count"], r["source_page"],
                )
                for r in op_rows
            ],
        )

        # 12. Audit findings
        f_rows = src.execute("SELECT * FROM nga_audit_findings").fetchall()
        dst.executemany(
            """INSERT INTO nga_audit_findings
               (fiscal_year, scope, category_no, category_title, raw_agency_name, agency_id, project_or_fund,
                observation, recommendation, agency_count, amount_php, secondary_amount_php, reported_amount_raw, source_page)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    r["fiscal_year"], r["scope"], r["category_no"], r["category_title"], r["raw_agency_name"],
                    ag_map.get(r["agency_id"]) if r["agency_id"] is not None else None,
                    r["project_or_fund"], r["observation"], r["recommendation"],
                    r["agency_count"], r["amount_php"], r["secondary_amount_php"], r["reported_amount_raw"], r["source_page"],
                )
                for r in f_rows
            ],
        )

        # 13. Prior-year recs
        pr_rows = src.execute("SELECT * FROM nga_prior_year_recs").fetchall()
        dst.executemany(
            """INSERT INTO nga_prior_year_recs
               (fiscal_year, scope, cluster_or_region, raw_agency_name, agency_id,
                total_recs, implemented_closed, not_implemented_total,
                not_impl_reiterated, not_impl_restated, not_impl_not_reiterated,
                implementation_rate_pct, remarks, source_page)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    r["fiscal_year"], r["scope"], r["cluster_or_region"], r["raw_agency_name"],
                    ag_map.get(r["agency_id"]) if r["agency_id"] is not None else None,
                    r["total_recs"], r["implemented_closed"], r["not_implemented_total"],
                    r["not_impl_reiterated"], r["not_impl_restated"], r["not_impl_not_reiterated"],
                    r["implementation_rate_pct"], r["remarks"], r["source_page"],
                )
                for r in pr_rows
            ],
        )

        src.close()
        dst.commit()

    return dst


def export_all_csvs(conn: sqlite3.Connection) -> None:
    CSV_DIR.mkdir(parents=True, exist_ok=True)
    for tbl in ALL_TABLES:
        cur = conn.execute(f"SELECT * FROM {tbl}")
        cols = [d[0] for d in cur.description]
        out_path = CSV_DIR / f"{tbl}.csv"
        with out_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(cur.fetchall())


def _select_dept_lines(conn: sqlite3.Connection, year: int, dept_id: int) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {"sfp": [], "sfperf": [], "scf": []}
    allowed = {"sfp": KEY_SFP_LINES, "sfperf": KEY_SFPERF_LINES, "scf": KEY_SCF_LINES}
    for st in ("sfp", "sfperf", "scf"):
        rows = conn.execute(
            """SELECT line_order, section, line_item, is_total, amount_php, source_page
               FROM nga_dept_fs_lines
               WHERE fiscal_year = ? AND statement_type = ? AND department_id = ?
               ORDER BY line_order""",
            (year, st, dept_id),
        ).fetchall()
        seen: set[tuple[str, str]] = set()
        for _, sec, item, is_tot, amt, pg in rows:
            clean_item = (item or "").strip()
            if year >= 2001 and clean_item not in allowed[st] and not (
                is_tot == 1
                and not clean_item.startswith("Net Value-")
                and not clean_item.startswith("Total Net Value")
            ):
                continue
            key = (sec or "", clean_item)
            if key in seen:
                continue
            seen.add(key)
            out[st].append(
                {
                    "section": sec or "",
                    "lineItem": clean_item,
                    "isTotal": bool(
                        is_tot
                        or clean_item.startswith(("Total ", "TOTAL ", "NET ASSETS", "EXCESS OF INCOME"))
                    ),
                    "amount": amt,
                    "page": pg,
                }
            )
    return out


def build_year_bundle(conn: sqlite3.Connection, year: int, available_years: list[int], dept_map: dict[int, dict]) -> tuple[dict, dict]:
    """Build per-year NGA JSON bundle + compact overview entry."""
    recon_path = YEARS_DIR / f"{year}_recon.json"
    recon = json.loads(recon_path.read_text()) if recon_path.exists() else {}
    recon25 = json.loads(RECON_2025_PATH.read_text()) if (year == 2025 and RECON_2025_PATH.exists()) else None

    sources = [
        {
            "volume": r["volume"],
            "filename": r["filename"],
            "pages": r["page_count"],
            "sha256": r["sha256"][:12],
            "standard": r["accounting_standard"],
        }
        for r in conn.execute("SELECT * FROM nga_source_reports WHERE fiscal_year = ? ORDER BY volume", (year,))
    ]
    standard = recon.get("standard") or (sources[0]["standard"] if sources else "IPSAS")

    dept_op_counts: dict[int, dict[str, int]] = {}
    for r in conn.execute(
        """SELECT a.department_id, op.opinion, COUNT(*) AS c
           FROM nga_audit_opinions op
           JOIN nga_agencies a ON a.id = op.agency_id
           WHERE op.fiscal_year = ? AND a.department_id IS NOT NULL
           GROUP BY a.department_id, op.opinion""",
        (year,),
    ):
        d = dept_op_counts.setdefault(r["department_id"], {"Unmodified": 0, "Qualified": 0, "Adverse": 0, "Disclaimer": 0})
        d[r["opinion"]] = r["c"]

    dept_saaodb = {
        r["department_id"]: dict(r)
        for r in conn.execute(
            "SELECT * FROM nga_agency_saaodb WHERE fiscal_year = ? AND row_level = 'department' AND department_id IS NOT NULL",
            (year,),
        )
    }
    dept_sched = {
        r["department_id"]: dict(r)
        for r in conn.execute(
            "SELECT * FROM nga_agency_schedules WHERE fiscal_year = ? AND row_level = 'department' AND department_id IS NOT NULL",
            (year,),
        )
    }
    ag_cnt_by_dept = {
        r["department_id"]: r["c"]
        for r in conn.execute(
            """SELECT department_id, COUNT(DISTINCT agency_id) AS c
               FROM (
                   SELECT department_id, agency_id FROM nga_agency_saaodb WHERE fiscal_year = ? AND agency_id IS NOT NULL
                   UNION ALL
                   SELECT department_id, agency_id FROM nga_agency_schedules WHERE fiscal_year = ? AND agency_id IS NOT NULL
                   UNION ALL
                   SELECT a.department_id, op.agency_id FROM nga_audit_opinions op JOIN nga_agencies a ON a.id = op.agency_id WHERE op.fiscal_year = ?
                   UNION ALL
                   SELECT a.department_id, pr.agency_id FROM nga_prior_year_recs pr JOIN nga_agencies a ON a.id = pr.agency_id WHERE pr.fiscal_year = ?
               )
               WHERE department_id IS NOT NULL
               GROUP BY department_id""",
            (year, year, year, year),
        )
    }

    departments = []
    for r in conn.execute(
        """SELECT * FROM nga_dept_financial_summary
           WHERE fiscal_year = ?
           ORDER BY COALESCE(total_assets_php, 0) DESC""",
        (year,),
    ):
        did = r["department_id"]
        if did is None or did not in dept_map:
            continue
        meta_d = dept_map[did]
        saa = dept_saaodb.get(did, {})
        sc = dept_sched.get(did, {})
        ops = dept_op_counts.get(did, {"Unmodified": 0, "Qualified": 0, "Adverse": 0, "Disclaimer": 0})
        departments.append(
            {
                "id": did,
                "name": meta_d["name"],
                "code": meta_d["code"],
                "category": meta_d["category"],
                "agencyCount": ag_cnt_by_dept.get(did, 0),
                "assets": r["total_assets_php"],
                "currentAssets": r["current_assets_php"],
                "nonCurrentAssets": r["non_current_assets_php"],
                "liabilities": r["total_liabilities_php"],
                "currentLiabilities": r["current_liabilities_php"],
                "nonCurrentLiabilities": r["non_current_liabilities_php"],
                "netAssets": r["net_assets_equity_php"],
                "revenue": r["total_revenue_php"],
                "expenses": r["total_operating_expenses_php"],
                "surplusCurrentOps": r["surplus_current_ops_php"],
                "netSubsidy": r["net_assistance_subsidy_php"],
                "surplusDeficit": r["surplus_deficit_php"],
                "cashOperating": r["net_cash_operating_php"],
                "cashInvesting": r["net_cash_investing_php"],
                "cashFinancing": r["net_cash_financing_php"],
                "cashEnding": r["cash_ending_php"],
                "appropriations": saa.get("appropriations_total_php"),
                "allotments": saa.get("allotments_total_php"),
                "obligations": saa.get("obligations_total_php"),
                "disbursements": saa.get("disbursements_total_php"),
                "unobligated": saa.get("unobligated_allotments_total_php"),
                "unpaid": saa.get("unpaid_obligations_total_php"),
                "obligationRatePct": saa.get("obligation_rate_pct"),
                "disbursementRatePct": saa.get("disbursement_rate_pct"),
                "ppe": sc.get("ppe_total_php"),
                "disallowances": sc.get("disallowances_charges_php"),
                "advances": sc.get("advances_total_php"),
                "opinions": ops,
                "statements": _select_dept_lines(conn, year, did),
            }
        )

    # Agencies present in this year
    saa_by_ag = {
        r["agency_id"]: dict(r)
        for r in conn.execute(
            "SELECT * FROM nga_agency_saaodb WHERE fiscal_year = ? AND row_level = 'agency' AND agency_id IS NOT NULL",
            (year,),
        )
    }
    sched_by_ag = {
        r["agency_id"]: dict(r)
        for r in conn.execute(
            "SELECT * FROM nga_agency_schedules WHERE fiscal_year = ? AND row_level = 'agency' AND agency_id IS NOT NULL",
            (year,),
        )
    }
    op_by_ag = {}
    for r in conn.execute("SELECT * FROM nga_audit_opinions WHERE fiscal_year = ? AND agency_id IS NOT NULL ORDER BY id", (year,)):
        op_by_ag.setdefault(r["agency_id"], dict(r))

    rec_by_ag = {}
    for r in conn.execute("SELECT * FROM nga_prior_year_recs WHERE fiscal_year = ? AND agency_id IS NOT NULL ORDER BY id", (year,)):
        rec_by_ag.setdefault(r["agency_id"], dict(r))

    find_agg_by_ag = {
        r["agency_id"]: {"count": r["c"], "amount": r["amt"]}
        for r in conn.execute(
            """SELECT agency_id, COUNT(*) AS c, COALESCE(SUM(amount_php), 0) AS amt
               FROM nga_audit_findings
               WHERE fiscal_year = ? AND agency_id IS NOT NULL
               GROUP BY agency_id""",
            (year,),
        )
    }

    agencies = []
    for r in conn.execute("SELECT id, department_id, canonical_name, acronym, agency_type, office_address FROM nga_agencies ORDER BY department_id, canonical_name"):
        aid = r["id"]
        saa = saa_by_ag.get(aid)
        sc = sched_by_ag.get(aid)
        op = op_by_ag.get(aid)
        pr = rec_by_ag.get(aid)
        fa = find_agg_by_ag.get(aid)
        if not any([saa, sc, op, pr, fa]):
            continue
        dmeta = dept_map[r["department_id"]]
        agencies.append(
            {
                "id": aid,
                "deptId": r["department_id"],
                "deptName": dmeta["name"],
                "deptCode": dmeta["code"],
                "name": r["canonical_name"],
                "acronym": r["acronym"] or (op["acronym"] if op else None),
                "agencyType": r["agency_type"],
                "address": r["office_address"],
                "appropriations": saa["appropriations_total_php"] if saa else None,
                "allotments": saa["allotments_total_php"] if saa else None,
                "obligations": saa["obligations_total_php"] if saa else None,
                "disbursements": saa["disbursements_total_php"] if saa else None,
                "unobligated": saa["unobligated_allotments_total_php"] if saa else None,
                "unpaid": saa["unpaid_obligations_total_php"] if saa else None,
                "obligationRatePct": saa["obligation_rate_pct"] if saa else None,
                "disbursementRatePct": saa["disbursement_rate_pct"] if saa else None,
                "cash": sc["cash_total_php"] if sc else None,
                "receivables": sc["receivables_net_total_php"] if sc else None,
                "disallowances": sc["disallowances_charges_php"] if sc else None,
                "advances": sc["advances_total_php"] if sc else None,
                "ppe": sc["ppe_total_php"] if sc else None,
                "finLiabilities": sc["financial_liabilities_total_php"] if sc else None,
                "trustLiabilities": sc["trust_liabilities_total_php"] if sc else None,
                "revenue": sc["revenue_total_php"] if sc else None,
                "expenses": sc["expenses_total_php"] if sc else None,
                "opinion": op["opinion"] if op else None,
                "opinionScope": op["scope"] if op else None,
                "modifiedReasonsCount": op["reasons_count"] if op else 0,
                "modifiedReasons": op["reasons_text"] if op else None,
                "priorRecsTotal": pr["total_recs"] if pr else None,
                "priorRecsImpl": pr["implemented_closed"] if pr else None,
                "priorRecsNotImpl": pr["not_implemented_total"] if pr else None,
                "priorRecsReiterated": pr["not_impl_reiterated"] if pr else None,
                "priorRecsRestated": pr["not_impl_restated"] if pr else None,
                "priorRecsNotReiterated": pr["not_impl_not_reiterated"] if pr else None,
                "priorRecsImplRatePct": pr["implementation_rate_pct"] if pr else None,
                "findingsCount": fa["count"] if fa else 0,
                "findingsAmount": fa["amount"] if fa else 0,
            }
        )

    ag_dept_code = {a["id"]: a["deptCode"] for a in agencies}

    opinions = [
        {
            "id": r["id"],
            "scope": r["scope"],
            "clusterOrRegion": r["cluster_or_region"],
            "agencyName": r["raw_agency_name"],
            "acronym": r["acronym"],
            "agencyId": r["agency_id"],
            "deptCode": ag_dept_code.get(r["agency_id"]),
            "opinion": r["opinion"],
            "reasonsCount": r["reasons_count"],
            "reasonsText": r["reasons_text"],
            "sourcePage": r["source_page"],
        }
        for r in conn.execute("SELECT * FROM nga_audit_opinions WHERE fiscal_year = ? ORDER BY id", (year,))
    ]

    findings = [
        {
            "id": r["id"],
            "scope": r["scope"],
            "categoryNo": r["category_no"],
            "categoryTitle": r["category_title"],
            "agencyName": r["raw_agency_name"],
            "agencyId": r["agency_id"],
            "deptCode": ag_dept_code.get(r["agency_id"]),
            "projectOrFund": r["project_or_fund"],
            "observation": r["observation"],
            "recommendation": r["recommendation"],
            "agencyCount": r["agency_count"],
            "amount": r["amount_php"],
            "secondaryAmount": r["secondary_amount_php"],
            "sourcePage": r["source_page"],
        }
        for r in conn.execute("SELECT * FROM nga_audit_findings WHERE fiscal_year = ? ORDER BY COALESCE(amount_php, 0) DESC, id", (year,))
    ]

    findings_categories = [
        {
            "scope": r["scope"],
            "categoryNo": r["category_no"],
            "categoryTitle": r["category_title"],
            "count": r["c"],
            "totalAmount": r["tot"],
        }
        for r in conn.execute(
            """SELECT scope, category_no, category_title, COUNT(*) AS c, COALESCE(SUM(amount_php), 0) AS tot
               FROM nga_audit_findings
               WHERE fiscal_year = ?
               GROUP BY scope, category_no, category_title
               ORDER BY tot DESC, c DESC""",
            (year,),
        )
    ]

    prior_year_recs = [
        {
            "id": r["id"],
            "scope": r["scope"],
            "clusterOrRegion": r["cluster_or_region"],
            "agencyName": r["raw_agency_name"],
            "agencyId": r["agency_id"],
            "deptCode": ag_dept_code.get(r["agency_id"]),
            "total": r["total_recs"],
            "implemented": r["implemented_closed"],
            "notImplemented": r["not_implemented_total"],
            "reiterated": r["not_impl_reiterated"],
            "restated": r["not_impl_restated"],
            "notReiterated": r["not_impl_not_reiterated"],
            "implRatePct": r["implementation_rate_pct"],
            "remarks": r["remarks"],
            "sourcePage": r["source_page"],
        }
        for r in conn.execute("SELECT * FROM nga_prior_year_recs WHERE fiscal_year = ? ORDER BY id", (year,))
    ]

    disallowances = sorted(
        [
            {
                "agencyId": a["id"],
                "agencyName": a["name"],
                "deptName": a["deptName"],
                "deptCode": a["deptCode"],
                "amount": a["disallowances"],
                "advances": a["advances"],
                "opinion": a["opinion"],
            }
            for a in agencies
            if (a["disallowances"] or 0) > 0
        ],
        key=lambda x: -(x["amount"] or 0),
    )

    overdrafts = [
        {
            "id": r["id"],
            "deptName": r["raw_dept_name"],
            "agencyName": r["raw_name"],
            "agencyId": r["agency_id"],
            "actCode": r["act_code"],
            "ps": r["ps_php"],
            "mooe": r["mooe_php"],
            "finex": r["finex_php"],
            "co": r["co_php"],
            "total": r["total_php"],
            "sourcePage": r["source_page"],
        }
        for r in conn.execute("SELECT * FROM nga_overdraft_allotments WHERE fiscal_year = ? ORDER BY COALESCE(total_php, 0) DESC", (year,))
    ]

    commitment_fees = [
        {
            "id": r["id"],
            "section": r["section"],
            "creditor": r["creditor"],
            "availingAgency": r["availing_agency"],
            "agencyId": r["agency_id"],
            "project": r["project"],
            "loanAccount": r["loan_account"],
            "amount": r["amount_php"],
            "sourcePage": r["source_page"],
        }
        for r in conn.execute("SELECT * FROM nga_commitment_fees WHERE fiscal_year = ? ORDER BY COALESCE(amount_php, 0) DESC", (year,))
    ]

    # Compute KPI totals (prefer verified published_total when reconciled <=1%, else DB SUM across depts/agencies)
    fs_rec = (recon25["vol2_department_fs"]["reconciliation"] if recon25 else recon.get("fs", {}).get("reconciliation")) or {}
    saa_rec = (recon25["vol2_agencies_and_schedules"]["saaodb"]["reconciliation"] if recon25 else recon.get("agencies_schedules", {}).get("saaodb", {}).get("reconciliation")) or {}
    sch_rec = (recon25["vol2_agencies_and_schedules"]["schedules"]["reconciliation"] if recon25 else recon.get("agencies_schedules", {}).get("schedules", {}).get("reconciliation")) or {}
    op_break = recon25["vol1_part6_opinions"]["breakdown"] if recon25 else recon.get("vol1_audit", {}).get("part6_opinions", {}).get("breakdown", [])
    ncr_rec = (recon25["vol1_part8_prior_year_recs"]["ncr_reconciliation"] if recon25 else recon.get("vol1_audit", {}).get("part8_prior_year_recs", {}).get("ncr_reconciliation")) or {}

    def _pick_metric(rec_dict: dict, db_sum: float | None, allow_neg: bool = False) -> float:
        pub = rec_dict.get("published_total") if "published_total" in rec_dict else rec_dict.get("published")
        dp = rec_dict.get("diff_pct") if "diff_pct" in rec_dict else rec_dict.get("dept_diff_pct")
        if pub is not None and dp is not None and abs(dp) <= 1.0:
            return float(pub)
        if db_sum is not None:
            return float(db_sum)
        return float(pub) if pub is not None else 0.0

    sum_fs = conn.execute(
        """SELECT SUM(total_assets_php), SUM(total_liabilities_php), SUM(net_assets_equity_php),
                  SUM(total_revenue_php), SUM(total_operating_expenses_php), SUM(surplus_deficit_php), SUM(cash_ending_php)
           FROM nga_dept_financial_summary WHERE fiscal_year = ?""",
        (year,),
    ).fetchone()

    assets_tot = float(sum_fs[0]) if (year >= 2014 and sum_fs[0] is not None) else _pick_metric(fs_rec.get("total_assets_php", {}), sum_fs[0])
    liab_tot = float(sum_fs[1]) if (year >= 2014 and sum_fs[1] is not None) else _pick_metric(fs_rec.get("total_liabilities_php", {}), sum_fs[1])
    net_tot = float(sum_fs[2]) if (year >= 2014 and sum_fs[2] is not None) else _pick_metric(fs_rec.get("net_assets_equity_php", {}), sum_fs[2], allow_neg=True)
    if net_tot == 0.0 and assets_tot and liab_tot:
        net_tot = assets_tot - liab_tot
    rev_tot = float(sum_fs[3]) if (year >= 2014 and sum_fs[3] is not None) else _pick_metric(fs_rec.get("total_revenue_php", {}), sum_fs[3])
    exp_tot = float(sum_fs[4]) if (year >= 2014 and sum_fs[4] is not None) else _pick_metric(fs_rec.get("total_operating_expenses_php", {}), sum_fs[4])
    surplus_tot = float(sum_fs[5]) if (year >= 2014 and sum_fs[5] is not None) else _pick_metric(fs_rec.get("surplus_deficit_php", {}), sum_fs[5], allow_neg=True)
    if surplus_tot == 0.0 and rev_tot and exp_tot:
        surplus_tot = rev_tot - exp_tot
    cash_end_tot = float(sum_fs[6]) if (year >= 2014 and sum_fs[6] is not None) else _pick_metric(fs_rec.get("cash_ending_php", {}), sum_fs[6])

    sum_saa = conn.execute(
        """SELECT SUM(appropriations_total_php), SUM(allotments_total_php), SUM(obligations_total_php),
                  SUM(disbursements_total_php), SUM(unobligated_allotments_total_php), SUM(unpaid_obligations_total_php)
           FROM nga_agency_saaodb WHERE fiscal_year = ? AND row_level = 'department'""",
        (year,),
    ).fetchone()
    appr_tot = _pick_metric(saa_rec.get("appropriations_total", {}), sum_saa[0])
    allot_tot = _pick_metric(saa_rec.get("allotments_total", {}), sum_saa[1])
    oblig_tot = _pick_metric(saa_rec.get("obligations_total", {}), sum_saa[2])
    disb_tot = _pick_metric(saa_rec.get("disbursements_total", {}), sum_saa[3])
    unoblig_tot = (allot_tot - oblig_tot) if (allot_tot and oblig_tot) else float(sum_saa[4] or 0.0)
    unpaid_tot = _pick_metric(saa_rec.get("unpaid_obligations_total", {}), sum_saa[5])
    oblig_rate = round(oblig_tot / allot_tot * 100.0, 2) if allot_tot > 0 else 0.0
    disb_rate = round(disb_tot / oblig_tot * 100.0, 2) if oblig_tot > 0 else 0.0

    sum_sch = conn.execute(
        """SELECT SUM(cash_total_php), SUM(receivables_net_total_php), SUM(disallowances_charges_php),
                  SUM(advances_total_php), SUM(ppe_total_php), SUM(financial_liabilities_total_php), SUM(trust_liabilities_total_php)
           FROM nga_agency_schedules WHERE fiscal_year = ? AND row_level = 'department'""",
        (year,),
    ).fetchone()
    sum_sch_ag = conn.execute(
        """SELECT SUM(cash_total_php), SUM(receivables_net_total_php), SUM(disallowances_charges_php),
                  SUM(advances_total_php), SUM(ppe_total_php), SUM(financial_liabilities_total_php), SUM(trust_liabilities_total_php)
           FROM nga_agency_schedules WHERE fiscal_year = ? AND row_level = 'agency'""",
        (year,),
    ).fetchone()

    def _sched_tot(prefix_match: str, col_idx: int) -> float:
        for k, v in sch_rec.items():
            if prefix_match in k and v.get("published") is not None:
                dp = v.get("agency_diff_pct")
                if dp is None or abs(dp) <= 1.0:
                    return float(v["published"])
        return float((sum_sch[col_idx] if sum_sch[col_idx] is not None else sum_sch_ag[col_idx]) or 0.0)

    op_totals = {"Unmodified": 0, "Qualified": 0, "Adverse": 0, "Disclaimer": 0}
    op_by_scope: dict[str, dict[str, int]] = {}
    for op in opinions:
        o = op["opinion"]
        if o in op_totals:
            op_totals[o] += 1
        sc_map = op_by_scope.setdefault(op["scope"], {"Unmodified": 0, "Qualified": 0, "Adverse": 0, "Disclaimer": 0, "total": 0})
        if o in sc_map:
            sc_map[o] += 1
        sc_map["total"] += 1

    sched_diffs = [
        abs(v["agency_diff_pct"])
        for v in sch_rec.values()
        if isinstance(v, dict) and v.get("agency_diff_pct") is not None
    ]
    sched_max_diff = round(max(sched_diffs), 4) if sched_diffs else None

    ncr_total_recs = int(ncr_rec.get("total_recs") or 0)
    ncr_impl = int(ncr_rec.get("implemented_closed") or 0)
    ncr_pub = ncr_rec.get("published_total_recs")
    ncr_matched_str = (
        f"{ncr_total_recs:,} / {ncr_pub:,}"
        if (ncr_pub is not None and ncr_total_recs > 0)
        else (f"{ncr_total_recs:,} NCR recs" if ncr_total_recs > 0 else None)
    )

    overdraft_tot = sum(o["total"] or 0.0 for o in overdrafts)
    commit_tot = sum(c["amount"] or 0.0 for c in commitment_fees)
    if recon25:
        overdraft_tot = float(recon25["vol2_agencies_and_schedules"]["schedule_4_overdraft"]["published_total"])
        commit_tot = float(recon25["vol2_agencies_and_schedules"]["schedule_21_commitment_fees"]["published_total"])

    app_note = (
        recon25["vol2_agencies_and_schedules"]["saaodb"]["notes"]
        if recon25
        else ("Combined NG Books + RA Books per department (NGAS)" if standard == "NGAS" else "Consolidated COA Annual Financial Report")
    )

    payload = {
        "meta": {
            "year": year,
            "availableYears": available_years,
            "accountingStandard": standard,
            "sources": sources,
            "reconciliation": {
                "deptFsAssetsDiffPct": fs_rec.get("total_assets_php", {}).get("diff_pct"),
                "saaodbAllotmentsDiffPct": saa_rec.get("allotments_total", {}).get("dept_diff_pct"),
                "schedulesMaxDiffPct": sched_max_diff,
                "ncrPriorRecsMatched": ncr_matched_str,
                "appropriationsSpfNote": app_note,
            },
        },
        "kpis": {
            "departmentCount": len(departments),
            "agencyCount": len(agencies),
            "assets": assets_tot,
            "liabilities": liab_tot,
            "netAssets": net_tot,
            "revenue": rev_tot,
            "expenses": exp_tot,
            "surplusDeficit": surplus_tot,
            "cashEnding": cash_end_tot,
            "appropriations": appr_tot,
            "allotments": allot_tot,
            "obligations": oblig_tot,
            "disbursements": disb_tot,
            "unobligated": unoblig_tot,
            "unpaid": unpaid_tot,
            "obligationRatePct": oblig_rate,
            "disbursementRatePct": disb_rate,
            "cashTotal": _sched_tot("Cash", 0),
            "receivablesTotal": _sched_tot("Receivables", 1),
            "disallowancesTotal": _sched_tot("Disallowances", 2),
            "disallowancesCount": len(disallowances),
            "advancesTotal": _sched_tot("Advances", 3),
            "ppeTotal": _sched_tot("PPE", 4),
            "finLiabilitiesTotal": _sched_tot("Financial Liabilities", 5),
            "trustLiabilitiesTotal": _sched_tot("Trust Liabilities", 6),
            "overdraftTotal": overdraft_tot,
            "commitmentFeesTotal": commit_tot,
            "opinionsTotal": sum(op_totals.values()),
            "opinionsCounts": op_totals,
            "opinionsByScope": op_by_scope,
            "findingsTotal": len(findings),
            "findingsNcrAmount": sum(f["amount"] or 0 for f in findings if f["scope"] == "ncr_nga"),
            "findingsCommonFinAmount": sum(f["amount"] or 0 for f in findings if f["scope"] == "common_financial"),
            "priorRecsNcrTotal": ncr_total_recs,
            "priorRecsNcrImpl": ncr_impl,
            "priorRecsNcrImplRatePct": round(ncr_impl / ncr_total_recs * 100.0, 2) if ncr_total_recs > 0 else 0.0,
            "priorRecsTotalRows": len(prior_year_recs),
        },
        "departments": departments,
        "agencies": agencies,
        "opinions": opinions,
        "findings": findings,
        "findingsCategories": findings_categories,
        "priorYearRecs": prior_year_recs,
        "compliance": {
            "disallowances": disallowances,
            "overdrafts": overdrafts,
            "commitmentFees": commitment_fees,
        },
    }

    overview_entry = {
        "year": year,
        "accountingStandard": standard,
        "departmentCount": len(departments),
        "agencyCount": len(agencies),
        "assets": assets_tot,
        "liabilities": liab_tot,
        "netAssets": net_tot,
        "revenue": rev_tot,
        "expenses": exp_tot,
        "surplusDeficit": surplus_tot,
        "allotments": allot_tot,
        "obligations": oblig_tot,
        "disbursements": disb_tot,
        "opinionsTotal": sum(op_totals.values()),
        "opinionsUnmodified": op_totals["Unmodified"],
        "opinionsQualified": op_totals["Qualified"],
        "opinionsAdverse": op_totals["Adverse"],
        "opinionsDisclaimer": op_totals["Disclaimer"],
        "findingsTotal": len(findings),
        "priorRecsTotal": len(prior_year_recs),
        "deptFsAssetsDiffPct": payload["meta"]["reconciliation"]["deptFsAssetsDiffPct"],
        "saaodbAllotmentsDiffPct": payload["meta"]["reconciliation"]["saaodbAllotmentsDiffPct"],
    }
    return payload, overview_entry


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge NGA year DBs, run QA remediation, export CSVs & build web JSON")
    parser.add_argument("--skip-merge", action="store_true", help="Skip re-merging per-year DBs and use existing data/nga_financials.sqlite")
    args = parser.parse_args()

    years = sorted(
        [int(p.stem) for p in YEARS_DIR.glob("*.sqlite") if p.stem.isdigit()],
        reverse=True,
    )
    if not years:
        raise RuntimeError(f"No per-year SQLite files found in {YEARS_DIR}")

    if args.skip_merge:
        if not OUT_DB.exists():
            raise RuntimeError(f"--skip-merge requested but {OUT_DB} does not exist")
        print(f"Opening existing {OUT_DB} (--skip-merge)...")
        conn = sqlite3.connect(str(OUT_DB))
        conn.row_factory = sqlite3.Row
    else:
        print(f"Merging {len(years)} years ({min(years)}-{max(years)}) into {OUT_DB}...")
        conn = merge_year_databases(years)

    print("Applying NGA QA remediations...")
    rem = apply_all_remediations(conn)
    for k, v in rem.items():
        if v:
            print(f"  [remediated] {k}: {v}")

    print("Exporting consolidated CSVs...")
    export_all_csvs(conn)

    dept_map: dict[int, dict] = {}
    for r in conn.execute("SELECT id, canonical_name, short_code, category FROM nga_departments"):
        dept_map[r["id"]] = {
            "id": r["id"],
            "name": r["canonical_name"],
            "code": r["short_code"] or r["canonical_name"][:12],
            "category": r["category"],
        }

    years_out_dir = WEB_NGA_DIR / "years"
    years_out_dir.mkdir(parents=True, exist_ok=True)
    overview_rows: list[dict] = []

    print("Generating web JSON bundles...")
    for y in years:
        payload, ov = build_year_bundle(conn, y, years, dept_map)
        out_file = years_out_dir / f"{y}.json"
        out_file.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        overview_rows.append(ov)
        size_kb = out_file.stat().st_size / 1024.0
        print(f"  [{y}] {out_file.name} ({size_kb:.1f} KB) | depts={ov['departmentCount']} ag={ov['agencyCount']} op={ov['opinionsTotal']} find={ov['findingsTotal']}")

    overview_payload = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "availableYears": years,
        "years": overview_rows,
    }
    ov_path = WEB_NGA_DIR / "overview.json"
    ov_path.write_text(json.dumps(overview_payload, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {ov_path} ({ov_path.stat().st_size / 1024.0:.1f} KB)")

    # Print final DB counts
    for tbl in ("nga_source_reports", "nga_departments", "nga_agencies", "nga_dept_financial_summary", "nga_dept_fs_lines", "nga_agency_saaodb", "nga_agency_schedules", "nga_audit_opinions", "nga_audit_findings", "nga_prior_year_recs"):
        cnt = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
        print(f"  {tbl}: {cnt:,} rows")
    conn.close()


if __name__ == "__main__":
    main()

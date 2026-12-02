"""Build pre-aggregated CY 2025 NGA Year Page JSON bundle from data/nga_2025_prototype.sqlite."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

ROOT = Path("/home/jason/projects/lgu-audit")
DB_PATH = ROOT / "data" / "nga_2025_prototype.sqlite"
RECON_PATH = ROOT / "data" / "nga_2025" / "reconciliation_report.json"
OUT_PATH = ROOT / "web" / "public" / "data" / "nga" / "years" / "2025.json"

# Key top-level & total lines to include in Department inline Financial Statements
KEY_SFP_LINES = {
    "Cash and Cash Equivalents",
    "Investments",
    "Receivables",
    "Inventories",
    "Other Current Assets",
    "Total Current Assets",
    "Long-term Investments",
    "Investment Property",
    "Property, Plant and Equipment",
    "Biological Assets",
    "Intangible Assets",
    "Other Non-Current Assets",
    "Total Non-Current Assets",
    "TOTAL ASSETS",
    "Financial Liabilities",
    "Inter-Agency Payables",
    "Intra-Agency Payables",
    "Trust Liabilities",
    "Deferred Credits/Unearned Income",
    "Provisions",
    "Other Payables",
    "Total Current Liabilities",
    "Total Non-Current Liabilities",
    "TOTAL LIABILITIES",
    "NET ASSETS (Total Assets less Total Liabilities)",
    "Accumulated Surplus/(Deficit)",
    "Total Net Assets/Equity",
}

KEY_SFPERF_LINES = {
    "Total Tax Revenue",
    "Total Service and Business Income",
    "Total Shares, Grants and Donations",
    "Total Gains",
    "Total Revenue",
    "Total Personnel Services",
    "Total Maintenance and Other Operating Expenses",
    "Total Financial Expenses",
    "Total Direct Costs",
    "Total Non-Cash Expenses",
    "Total Current Operating Expenses",
    "Surplus (Deficit) from Current Operations",
    "Total Assistance/Subsidy",
    "Net Financial Assistance/Subsidy",
    "Total Non-Operating Income/(Losses)",
    "Surplus (Deficit) for the Period",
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
}


def _select_dept_lines(conn: sqlite3.Connection, dept_id: int) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {"sfp": [], "sfperf": [], "scf": []}
    allowed = {"sfp": KEY_SFP_LINES, "sfperf": KEY_SFPERF_LINES, "scf": KEY_SCF_LINES}
    for st in ("sfp", "sfperf", "scf"):
        rows = conn.execute(
            """SELECT line_order, section, line_item, is_total, amount_php, source_page
               FROM nga_dept_fs_lines
               WHERE fiscal_year = 2025 AND statement_type = ? AND department_id = ?
               ORDER BY line_order""",
            (st, dept_id),
        ).fetchall()
        seen: set[tuple[str, str]] = set()
        for lo, sec, item, is_tot, amt, pg in rows:
            clean_item = (item or "").strip()
            if clean_item not in allowed[st] and not (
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
                    "isTotal": bool(is_tot or clean_item.startswith("Total ") or clean_item.startswith("TOTAL ") or clean_item.startswith("NET ASSETS")),
                    "amount": amt,
                    "page": pg,
                }
            )
    return out


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    recon = json.loads(RECON_PATH.read_text(encoding="utf-8"))

    sources = [
        {
            "volume": r["volume"],
            "filename": r["filename"],
            "pages": r["page_count"],
            "sha256": r["sha256"][:12],
            "standard": r["accounting_standard"],
        }
        for r in conn.execute("SELECT * FROM nga_source_reports WHERE fiscal_year = 2025 ORDER BY volume")
    ]

    # Department-level lookups
    dept_map: dict[int, dict] = {}
    for r in conn.execute("SELECT id, canonical_name, short_code, category FROM nga_departments"):
        dept_map[r["id"]] = {
            "id": r["id"],
            "name": r["canonical_name"],
            "code": r["short_code"] or r["canonical_name"][:12],
            "category": r["category"],
        }

    # Precompute agency opinion counts per department
    dept_op_counts: dict[int, dict[str, int]] = {}
    for r in conn.execute(
        """SELECT a.department_id, op.opinion, COUNT(*) AS c
           FROM nga_audit_opinions op
           JOIN nga_agencies a ON a.id = op.agency_id
           WHERE op.fiscal_year = 2025
           GROUP BY a.department_id, op.opinion"""
    ):
        d = dept_op_counts.setdefault(
            r["department_id"], {"Unmodified": 0, "Qualified": 0, "Adverse": 0, "Disclaimer": 0}
        )
        d[r["opinion"]] = r["c"]

    # Department SAAODB & Schedules
    dept_saaodb = {
        r["department_id"]: dict(r)
        for r in conn.execute(
            "SELECT * FROM nga_agency_saaodb WHERE fiscal_year = 2025 AND row_level = 'department'"
        )
    }
    dept_sched = {
        r["department_id"]: dict(r)
        for r in conn.execute(
            "SELECT * FROM nga_agency_schedules WHERE fiscal_year = 2025 AND row_level = 'department'"
        )
    }
    dept_agency_cnt = {
        r["department_id"]: r["c"]
        for r in conn.execute("SELECT department_id, COUNT(*) AS c FROM nga_agencies GROUP BY department_id")
    }

    departments = []
    for r in conn.execute(
        """SELECT * FROM nga_dept_financial_summary
           WHERE fiscal_year = 2025
           ORDER BY COALESCE(total_assets_php, 0) DESC"""
    ):
        did = r["department_id"]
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
                "agencyCount": dept_agency_cnt.get(did, 0),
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
                "statements": _select_dept_lines(conn, did),
            }
        )

    # Agencies (aggregate/deduplicate cleanly per agency_id)
    saa_by_ag = {
        r["agency_id"]: dict(r)
        for r in conn.execute(
            "SELECT * FROM nga_agency_saaodb WHERE fiscal_year = 2025 AND row_level = 'agency' AND agency_id IS NOT NULL"
        )
    }
    sched_by_ag = {
        r["agency_id"]: dict(r)
        for r in conn.execute(
            "SELECT * FROM nga_agency_schedules WHERE fiscal_year = 2025 AND row_level = 'agency' AND agency_id IS NOT NULL"
        )
    }
    op_by_ag = {}
    for r in conn.execute(
        "SELECT * FROM nga_audit_opinions WHERE fiscal_year = 2025 AND agency_id IS NOT NULL ORDER BY id"
    ):
        op_by_ag.setdefault(r["agency_id"], dict(r))

    rec_by_ag = {}
    for r in conn.execute(
        "SELECT * FROM nga_prior_year_recs WHERE fiscal_year = 2025 AND agency_id IS NOT NULL ORDER BY id"
    ):
        rec_by_ag.setdefault(r["agency_id"], dict(r))

    find_agg_by_ag = {
        r["agency_id"]: {"count": r["c"], "amount": r["amt"]}
        for r in conn.execute(
            """SELECT agency_id, COUNT(*) AS c, COALESCE(SUM(amount_php), 0) AS amt
               FROM nga_audit_findings
               WHERE fiscal_year = 2025 AND agency_id IS NOT NULL
               GROUP BY agency_id"""
        )
    }

    agencies = []
    for r in conn.execute(
        """SELECT a.id, a.department_id, a.canonical_name, a.acronym, a.agency_type, a.office_address
           FROM nga_agencies a
           ORDER BY a.department_id, a.canonical_name"""
    ):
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
        for r in conn.execute("SELECT * FROM nga_audit_opinions WHERE fiscal_year = 2025 ORDER BY id")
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
        for r in conn.execute(
            "SELECT * FROM nga_audit_findings WHERE fiscal_year = 2025 ORDER BY COALESCE(amount_php, 0) DESC, id"
        )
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
               WHERE fiscal_year = 2025
               GROUP BY scope, category_no, category_title
               ORDER BY tot DESC, c DESC"""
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
        for r in conn.execute("SELECT * FROM nga_prior_year_recs WHERE fiscal_year = 2025 ORDER BY id")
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
        for r in conn.execute(
            "SELECT * FROM nga_overdraft_allotments WHERE fiscal_year = 2025 ORDER BY COALESCE(total_php, 0) DESC"
        )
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
        for r in conn.execute(
            "SELECT * FROM nga_commitment_fees WHERE fiscal_year = 2025 ORDER BY COALESCE(amount_php, 0) DESC"
        )
    ]

    # Aggregate KPIs from verified reconciliation report & DB
    fs_rec = recon["vol2_department_fs"]["reconciliation"]
    saa_rec = recon["vol2_agencies_and_schedules"]["saaodb"]["reconciliation"]
    sch_rec = recon["vol2_agencies_and_schedules"]["schedules"]["reconciliation"]
    op_break = recon["vol1_part6_opinions"]["breakdown"]
    ncr_rec = recon["vol1_part8_prior_year_recs"]["ncr_reconciliation"]

    op_totals = {"Unmodified": 0, "Qualified": 0, "Adverse": 0, "Disclaimer": 0}
    op_by_scope: dict[str, dict[str, int]] = {}
    for row in op_break:
        op_totals[row["opinion"]] += row["count"]
        sc_map = op_by_scope.setdefault(
            row["scope"], {"Unmodified": 0, "Qualified": 0, "Adverse": 0, "Disclaimer": 0, "total": 0}
        )
        sc_map[row["opinion"]] += row["count"]
        sc_map["total"] += row["count"]

    allot_pub = saa_rec["allotments_total"]["published"]
    oblig_pub = saa_rec["obligations_total"]["published"]
    disb_pub = saa_rec["disbursements_total"]["published"]

    payload = {
        "meta": {
            "year": 2025,
            "availableYears": [2025],
            "accountingStandard": "IPSAS",
            "sources": sources,
            "reconciliation": {
                "deptFsAssetsDiffPct": fs_rec["total_assets_php"]["diff_pct"],
                "saaodbAllotmentsDiffPct": saa_rec["allotments_total"]["dept_diff_pct"],
                "schedulesMaxDiffPct": max(
                    abs(v.get("agency_diff_pct") or 0.0) for v in sch_rec.values()
                ),
                "ncrPriorRecsMatched": f"{ncr_rec['total_recs']:,} / {ncr_rec['published_total_recs']:,}",
                "appropriationsSpfNote": recon["vol2_agencies_and_schedules"]["saaodb"]["notes"],
            },
        },
        "kpis": {
            "departmentCount": len(departments),
            "agencyCount": len(agencies),
            "assets": fs_rec["total_assets_php"]["published_total"],
            "liabilities": fs_rec["total_liabilities_php"]["published_total"],
            "netAssets": fs_rec["net_assets_equity_php"]["published_total"],
            "revenue": fs_rec["total_revenue_php"]["published_total"],
            "expenses": fs_rec["total_operating_expenses_php"]["published_total"],
            "surplusDeficit": fs_rec["surplus_deficit_php"]["published_total"],
            "cashEnding": fs_rec["cash_ending_php"]["published_total"],
            "appropriations": saa_rec["appropriations_total"]["published"],
            "allotments": allot_pub,
            "obligations": oblig_pub,
            "disbursements": disb_pub,
            "unobligated": allot_pub - oblig_pub,
            "unpaid": saa_rec["unpaid_obligations_total"]["published"],
            "obligationRatePct": round(oblig_pub / allot_pub * 100.0, 2),
            "disbursementRatePct": round(disb_pub / oblig_pub * 100.0, 2),
            "cashTotal": sch_rec["Schedule 5: Cash and Cash Equivalents"]["published"],
            "receivablesTotal": sch_rec["Schedule 11: Net Receivables"]["published"],
            "disallowancesTotal": sch_rec["Schedule 12: Receivables - Disallowances/Charges"]["published"],
            "disallowancesCount": len(disallowances),
            "advancesTotal": sch_rec["Schedule 14: Advances"]["published"],
            "ppeTotal": sch_rec["Schedule 15: PPE"]["published"],
            "finLiabilitiesTotal": sch_rec["Schedule 17: Financial Liabilities"]["published"],
            "trustLiabilitiesTotal": sch_rec["Schedule 18: Trust Liabilities"]["published"],
            "overdraftTotal": recon["vol2_agencies_and_schedules"]["schedule_4_overdraft"]["published_total"],
            "commitmentFeesTotal": recon["vol2_agencies_and_schedules"]["schedule_21_commitment_fees"]["published_total"],
            "opinionsTotal": sum(op_totals.values()),
            "opinionsCounts": op_totals,
            "opinionsByScope": op_by_scope,
            "findingsTotal": len(findings),
            "findingsNcrAmount": sum(f["amount"] or 0 for f in findings if f["scope"] == "ncr_nga"),
            "findingsCommonFinAmount": sum(f["amount"] or 0 for f in findings if f["scope"] == "common_financial"),
            "priorRecsNcrTotal": ncr_rec["total_recs"],
            "priorRecsNcrImpl": ncr_rec["implemented_closed"],
            "priorRecsNcrImplRatePct": round(ncr_rec["implemented_closed"] / ncr_rec["total_recs"] * 100.0, 2),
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

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    size_kb = OUT_PATH.stat().st_size / 1024.0
    print(f"Wrote {OUT_PATH} ({size_kb:.1f} KB)")
    print(f"  Departments={len(departments)}, Agencies={len(agencies)}, Opinions={len(opinions)}, Findings={len(findings)}, PriorRecs={len(prior_year_recs)}")


if __name__ == "__main__":
    main()

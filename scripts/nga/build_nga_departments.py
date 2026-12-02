"""Build National Government Department index (departments.json) and per-department
multi-year dossier JSONs (departments/{slug}.json) from data/nga_financials.sqlite.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts.nga.merge_and_build_web import KEY_SCF_LINES, KEY_SFPERF_LINES, KEY_SFP_LINES

DB_PATH = ROOT / "data" / "nga_financials.sqlite"
OUT_INDEX = ROOT / "web" / "public" / "data" / "nga" / "departments.json"
OUT_DIR = ROOT / "web" / "public" / "data" / "nga" / "departments"

# Fold historical raw department name variants into their canonical short_code
FOLD_NAME_TO_CODE = {
    "Metro Manila Development Authority": "MMDA",
    "Autonomous Regions in Muslim Mindanao": "ARMM",
    "National Economic and Dev't Authority": "DEPDev",
    "Department of Transportation and Communication": "DOTC",
}


def _select_lines_multi_dept(
    conn: sqlite3.Connection, year: int, dept_ids: list[int]
) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {"sfp": [], "sfperf": [], "scf": []}
    allowed = {"sfp": KEY_SFP_LINES, "sfperf": KEY_SFPERF_LINES, "scf": KEY_SCF_LINES}
    placeholders = ",".join("?" for _ in dept_ids)
    # Order so primary canonical ID comes first
    for st in ("sfp", "sfperf", "scf"):
        rows = conn.execute(
            f"""SELECT department_id, line_order, section, line_item, is_total, amount_php, source_page
                FROM nga_dept_fs_lines
                WHERE fiscal_year = ? AND statement_type = ? AND department_id IN ({placeholders})
                ORDER BY line_order""",
            (year, st, *dept_ids),
        ).fetchall()
        seen: set[tuple[str, str]] = set()
        for _, _, sec, item, is_tot, amt, pg in rows:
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


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    # Year -> accounting standard
    year_std = {
        r["fiscal_year"]: r["accounting_standard"]
        for r in conn.execute("SELECT DISTINCT fiscal_year, accounting_standard FROM nga_source_reports")
    }

    # Canonical departments with short_code & at least 1 summary row
    canon_rows = conn.execute(
        """SELECT d.id, d.canonical_name, d.short_code, d.category
           FROM nga_departments d
           WHERE d.short_code IS NOT NULL
             AND EXISTS (SELECT 1 FROM nga_dept_financial_summary s WHERE s.department_id = d.id)
           ORDER BY d.canonical_name"""
    ).fetchall()

    code_to_canon = {r["short_code"]: dict(r) for r in canon_rows}

    # Map every canonical dept -> list of DB department_ids (primary + folded historical aliases)
    folded_ids_by_code: dict[str, list[int]] = {r["short_code"]: [r["id"]] for r in canon_rows}
    for r in conn.execute("SELECT id, canonical_name FROM nga_departments"):
        target_code = FOLD_NAME_TO_CODE.get(r["canonical_name"])
        if target_code and target_code in folded_ids_by_code and r["id"] not in folded_ids_by_code[target_code]:
            folded_ids_by_code[target_code].append(r["id"])

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    index_entries: list[dict] = []

    for r in canon_rows:
        did = r["id"]
        code = r["short_code"]
        slug = code.lower()
        name = r["canonical_name"]
        category = r["category"]
        dept_ids = folded_ids_by_code[code]
        ph = ",".join("?" for _ in dept_ids)

        # Fetch all financial summaries across years for dept_ids
        sum_rows = conn.execute(
            f"""SELECT * FROM nga_dept_financial_summary
                WHERE department_id IN ({ph})
                ORDER BY fiscal_year ASC""",
            dept_ids,
        ).fetchall()
        if not sum_rows:
            continue

        # Prefer primary ID when both exist in the same year
        sum_by_yr: dict[int, dict] = {}
        for sr in sum_rows:
            fy = sr["fiscal_year"]
            d = dict(sr)
            if fy not in sum_by_yr or sr["department_id"] == did:
                sum_by_yr[fy] = d

        # Preload agencies belonging to dept_ids
        ag_rows = conn.execute(
            f"""SELECT id, department_id, canonical_name, acronym, agency_type, office_address
                FROM nga_agencies WHERE department_id IN ({ph})
                ORDER BY canonical_name""",
            dept_ids,
        ).fetchall()
        ag_map = {ar["id"]: dict(ar) for ar in ag_rows}
        ag_ids = list(ag_map.keys())
        ag_ph = ",".join("?" for _ in ag_ids) if ag_ids else None

        # SAAODB dept-level + agency-level
        saa_dept_by_yr: dict[int, dict] = {}
        for sr in conn.execute(
            f"""SELECT * FROM nga_agency_saaodb
                WHERE department_id IN ({ph}) AND row_level = 'department'""",
            dept_ids,
        ):
            fy = sr["fiscal_year"]
            if fy not in saa_dept_by_yr or sr["department_id"] == did:
                saa_dept_by_yr[fy] = dict(sr)

        saa_ag_by_yr: dict[int, dict[int, dict]] = {}
        for sr in conn.execute(
            f"""SELECT * FROM nga_agency_saaodb
                WHERE department_id IN ({ph}) AND row_level = 'agency' AND agency_id IS NOT NULL""",
            dept_ids,
        ):
            saa_ag_by_yr.setdefault(sr["fiscal_year"], {})[sr["agency_id"]] = dict(sr)

        # Schedules dept-level + agency-level
        sch_dept_by_yr: dict[int, dict] = {}
        for sr in conn.execute(
            f"""SELECT * FROM nga_agency_schedules
                WHERE department_id IN ({ph}) AND row_level = 'department'""",
            dept_ids,
        ):
            fy = sr["fiscal_year"]
            if fy not in sch_dept_by_yr or sr["department_id"] == did:
                sch_dept_by_yr[fy] = dict(sr)

        sch_ag_by_yr: dict[int, dict[int, dict]] = {}
        for sr in conn.execute(
            f"""SELECT * FROM nga_agency_schedules
                WHERE department_id IN ({ph}) AND row_level = 'agency' AND agency_id IS NOT NULL""",
            dept_ids,
        ):
            sch_ag_by_yr.setdefault(sr["fiscal_year"], {})[sr["agency_id"]] = dict(sr)

        # Opinions, Findings, Prior Recs, Compliance (scoped to ag_ids or dept_ids)
        opinions_by_yr: dict[int, list[dict]] = {}
        findings_by_yr: dict[int, list[dict]] = {}
        recs_by_yr: dict[int, list[dict]] = {}
        overdrafts_by_yr: dict[int, list[dict]] = {}
        commit_by_yr: dict[int, list[dict]] = {}

        if ag_ph:
            for op in conn.execute(
                f"SELECT * FROM nga_audit_opinions WHERE agency_id IN ({ag_ph}) ORDER BY fiscal_year DESC, id",
                ag_ids,
            ):
                opinions_by_yr.setdefault(op["fiscal_year"], []).append(
                    {
                        "id": op["id"],
                        "scope": op["scope"],
                        "clusterOrRegion": op["cluster_or_region"],
                        "agencyName": op["raw_agency_name"],
                        "acronym": op["acronym"],
                        "agencyId": op["agency_id"],
                        "deptCode": code,
                        "opinion": op["opinion"],
                        "reasonsCount": op["reasons_count"],
                        "reasonsText": op["reasons_text"],
                        "sourcePage": op["source_page"],
                    }
                )

            for frow in conn.execute(
                f"""SELECT * FROM nga_audit_findings
                    WHERE agency_id IN ({ag_ph})
                    ORDER BY fiscal_year DESC, COALESCE(amount_php, 0) DESC, id""",
                ag_ids,
            ):
                findings_by_yr.setdefault(frow["fiscal_year"], []).append(
                    {
                        "id": frow["id"],
                        "scope": frow["scope"],
                        "categoryNo": frow["category_no"],
                        "categoryTitle": frow["category_title"],
                        "agencyName": frow["raw_agency_name"],
                        "agencyId": frow["agency_id"],
                        "deptCode": code,
                        "projectOrFund": frow["project_or_fund"],
                        "observation": frow["observation"],
                        "recommendation": frow["recommendation"],
                        "agencyCount": frow["agency_count"],
                        "amount": frow["amount_php"],
                        "secondaryAmount": frow["secondary_amount_php"],
                        "sourcePage": frow["source_page"],
                    }
                )

            for pr in conn.execute(
                f"SELECT * FROM nga_prior_year_recs WHERE agency_id IN ({ag_ph}) ORDER BY fiscal_year DESC, id",
                ag_ids,
            ):
                recs_by_yr.setdefault(pr["fiscal_year"], []).append(
                    {
                        "id": pr["id"],
                        "scope": pr["scope"],
                        "clusterOrRegion": pr["cluster_or_region"],
                        "agencyName": pr["raw_agency_name"],
                        "agencyId": pr["agency_id"],
                        "deptCode": code,
                        "total": pr["total_recs"],
                        "implemented": pr["implemented_closed"],
                        "notImplemented": pr["not_implemented_total"],
                        "reiterated": pr["not_impl_reiterated"],
                        "restated": pr["not_impl_restated"],
                        "notReiterated": pr["not_impl_not_reiterated"],
                        "implRatePct": pr["implementation_rate_pct"],
                        "remarks": pr["remarks"],
                        "sourcePage": pr["source_page"],
                    }
                )

            for cf in conn.execute(
                f"""SELECT * FROM nga_commitment_fees
                    WHERE agency_id IN ({ag_ph})
                    ORDER BY fiscal_year DESC, COALESCE(amount_php, 0) DESC""",
                ag_ids,
            ):
                commit_by_yr.setdefault(cf["fiscal_year"], []).append(
                    {
                        "id": cf["id"],
                        "section": cf["section"],
                        "creditor": cf["creditor"],
                        "availingAgency": cf["availing_agency"],
                        "agencyId": cf["agency_id"],
                        "project": cf["project"],
                        "loanAccount": cf["loan_account"],
                        "amount": cf["amount_php"],
                        "sourcePage": cf["source_page"],
                    }
                )

        for ov in conn.execute(
            f"""SELECT * FROM nga_overdraft_allotments
                WHERE department_id IN ({ph})
                ORDER BY fiscal_year DESC, COALESCE(total_php, 0) DESC""",
            dept_ids,
        ):
            overdrafts_by_yr.setdefault(ov["fiscal_year"], []).append(
                {
                    "id": ov["id"],
                    "deptName": ov["raw_dept_name"],
                    "agencyName": ov["raw_name"],
                    "agencyId": ov["agency_id"],
                    "actCode": ov["act_code"],
                    "ps": ov["ps_php"],
                    "mooe": ov["mooe_php"],
                    "finex": ov["finex_php"],
                    "co": ov["co_php"],
                    "total": ov["total_php"],
                    "sourcePage": ov["source_page"],
                }
            )

        all_years = sorted(
            set(sum_by_yr.keys()) | set(saa_dept_by_yr.keys()),
            reverse=True,
        )
        all_years_asc = sorted(all_years)

        history: list[dict] = []
        statements_by_year: dict[str, dict] = {}
        agencies_by_year: dict[str, list[dict]] = {}
        opinions_out: dict[str, list[dict]] = {}
        findings_out: dict[str, list[dict]] = {}
        recs_out: dict[str, list[dict]] = {}
        compliance_out: dict[str, dict] = {}

        for fy in all_years_asc:
            sr = sum_by_yr.get(fy, {})
            saa = saa_dept_by_yr.get(fy, {})
            sc = sch_dept_by_yr.get(fy, {})
            ops = opinions_by_yr.get(fy, [])
            fnds = findings_by_yr.get(fy, [])
            prs = recs_by_yr.get(fy, [])

            op_counts = {"Unmodified": 0, "Qualified": 0, "Adverse": 0, "Disclaimer": 0}
            for o in ops:
                if o["opinion"] in op_counts:
                    op_counts[o["opinion"]] += 1

            # Assemble agencies present in this year
            saa_ag_map = saa_ag_by_yr.get(fy, {})
            sch_ag_map = sch_ag_by_yr.get(fy, {})
            op_ag_map = {o["agencyId"]: o for o in ops if o.get("agencyId")}
            pr_ag_map = {p["agencyId"]: p for p in prs if p.get("agencyId")}
            fnd_ag_agg: dict[int, tuple[int, float]] = {}
            for fn in fnds:
                aid = fn.get("agencyId")
                if aid:
                    c0, a0 = fnd_ag_agg.get(aid, (0, 0.0))
                    fnd_ag_agg[aid] = (c0 + 1, a0 + (fn.get("amount") or 0.0))

            yr_ag_ids = sorted(
                set(saa_ag_map.keys())
                | set(sch_ag_map.keys())
                | set(op_ag_map.keys())
                | set(pr_ag_map.keys())
                | set(fnd_ag_agg.keys()),
                key=lambda x: ag_map[x]["canonical_name"] if x in ag_map else str(x),
            )
            yr_agencies = []
            for aid in yr_ag_ids:
                ameta = ag_map.get(aid)
                if not ameta:
                    continue
                asaa = saa_ag_map.get(aid)
                asc_row = sch_ag_map.get(aid)
                aop = op_ag_map.get(aid)
                apr = pr_ag_map.get(aid)
                afn = fnd_ag_agg.get(aid)
                yr_agencies.append(
                    {
                        "id": aid,
                        "deptId": did,
                        "deptName": name,
                        "deptCode": code,
                        "name": ameta["canonical_name"],
                        "acronym": ameta["acronym"] or (aop["acronym"] if aop else None),
                        "agencyType": ameta["agency_type"],
                        "address": ameta["office_address"],
                        "appropriations": asaa["appropriations_total_php"] if asaa else None,
                        "allotments": asaa["allotments_total_php"] if asaa else None,
                        "obligations": asaa["obligations_total_php"] if asaa else None,
                        "disbursements": asaa["disbursements_total_php"] if asaa else None,
                        "unobligated": asaa["unobligated_allotments_total_php"] if asaa else None,
                        "unpaid": asaa["unpaid_obligations_total_php"] if asaa else None,
                        "obligationRatePct": asaa["obligation_rate_pct"] if asaa else None,
                        "disbursementRatePct": asaa["disbursement_rate_pct"] if asaa else None,
                        "cash": asc_row["cash_total_php"] if asc_row else None,
                        "receivables": asc_row["receivables_net_total_php"] if asc_row else None,
                        "disallowances": asc_row["disallowances_charges_php"] if asc_row else None,
                        "advances": asc_row["advances_total_php"] if asc_row else None,
                        "ppe": asc_row["ppe_total_php"] if asc_row else None,
                        "finLiabilities": asc_row["financial_liabilities_total_php"] if asc_row else None,
                        "trustLiabilities": asc_row["trust_liabilities_total_php"] if asc_row else None,
                        "revenue": asc_row["revenue_total_php"] if asc_row else None,
                        "expenses": asc_row["expenses_total_php"] if asc_row else None,
                        "opinion": aop["opinion"] if aop else None,
                        "opinionScope": aop["scope"] if aop else None,
                        "modifiedReasonsCount": aop["reasonsCount"] if aop else 0,
                        "modifiedReasons": aop["reasonsText"] if aop else None,
                        "priorRecsTotal": apr["total"] if apr else None,
                        "priorRecsImpl": apr["implemented"] if apr else None,
                        "priorRecsNotImpl": apr["notImplemented"] if apr else None,
                        "priorRecsReiterated": apr["reiterated"] if apr else None,
                        "priorRecsRestated": apr["restated"] if apr else None,
                        "priorRecsNotReiterated": apr["notReiterated"] if apr else None,
                        "priorRecsImplRatePct": apr["implRatePct"] if apr else None,
                        "findingsCount": afn[0] if afn else 0,
                        "findingsAmount": afn[1] if afn else 0,
                    }
                )

            history.append(
                {
                    "year": fy,
                    "accountingStandard": year_std.get(fy, "IPSAS"),
                    "agencyCount": len(yr_agencies),
                    "assets": sr.get("total_assets_php"),
                    "currentAssets": sr.get("current_assets_php"),
                    "nonCurrentAssets": sr.get("non_current_assets_php"),
                    "liabilities": sr.get("total_liabilities_php"),
                    "currentLiabilities": sr.get("current_liabilities_php"),
                    "nonCurrentLiabilities": sr.get("non_current_liabilities_php"),
                    "netAssets": sr.get("net_assets_equity_php"),
                    "revenue": sr.get("total_revenue_php"),
                    "expenses": sr.get("total_operating_expenses_php"),
                    "surplusCurrentOps": sr.get("surplus_current_ops_php"),
                    "netSubsidy": sr.get("net_assistance_subsidy_php"),
                    "surplusDeficit": sr.get("surplus_deficit_php"),
                    "cashOperating": sr.get("net_cash_operating_php"),
                    "cashInvesting": sr.get("net_cash_investing_php"),
                    "cashFinancing": sr.get("net_cash_financing_php"),
                    "cashEnding": sr.get("cash_ending_php"),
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
                    "opinions": op_counts,
                    "findingsCount": len(fnds),
                    "findingsAmount": sum(f.get("amount") or 0.0 for f in fnds),
                    "priorRecsCount": len(prs),
                }
            )

            statements_by_year[str(fy)] = _select_lines_multi_dept(conn, fy, dept_ids)
            agencies_by_year[str(fy)] = yr_agencies
            if ops:
                opinions_out[str(fy)] = ops
            if fnds:
                findings_out[str(fy)] = fnds
            if prs:
                recs_out[str(fy)] = prs
            if overdrafts_by_yr.get(fy) or commit_by_yr.get(fy):
                compliance_out[str(fy)] = {
                    "overdrafts": overdrafts_by_yr.get(fy, []),
                    "commitmentFees": commit_by_yr.get(fy, []),
                }

        first_year = all_years_asc[0]
        latest_year = all_years_asc[-1]
        is_active = latest_year == 2025
        latest_h = history[-1]
        # Assets CAGR between earliest positive assets year and latest positive assets year
        pos_assets = [h for h in history if (h["assets"] or 0) > 0]
        assets_cagr = None
        if len(pos_assets) >= 2:
            a0, y0 = pos_assets[0]["assets"], pos_assets[0]["year"]
            a1, y1 = pos_assets[-1]["assets"], pos_assets[-1]["year"]
            if y1 > y0 and a0 > 0:
                assets_cagr = round((pow(a1 / a0, 1.0 / (y1 - y0)) - 1.0) * 100.0, 2)

        dossier = {
            "meta": {
                "id": did,
                "slug": slug,
                "code": code,
                "name": name,
                "category": category,
                "isActive": is_active,
                "firstYear": first_year,
                "latestYear": latest_year,
                "yearsCount": len(all_years),
                "availableYears": all_years,
                "assetsCagr": assets_cagr,
            },
            "history": history,
            "statementsByYear": statements_by_year,
            "agenciesByYear": agencies_by_year,
            "opinionsByYear": opinions_out,
            "findingsByYear": findings_out,
            "priorRecsByYear": recs_out,
            "complianceByYear": compliance_out,
        }
        (OUT_DIR / f"{slug}.json").write_text(json.dumps(dossier, separators=(",", ":")), encoding="utf-8")

        index_entries.append(
            {
                "id": did,
                "slug": slug,
                "code": code,
                "name": name,
                "category": category,
                "isActive": is_active,
                "firstYear": first_year,
                "latestYear": latest_year,
                "yearsCount": len(all_years),
                "agencyCount": latest_h["agencyCount"],
                "latestAssets": latest_h["assets"],
                "latestLiabilities": latest_h["liabilities"],
                "latestNetAssets": latest_h["netAssets"],
                "latestRevenue": latest_h["revenue"],
                "latestExpenses": latest_h["expenses"],
                "latestSurplusDeficit": latest_h["surplusDeficit"],
                "latestAllotments": latest_h["allotments"],
                "latestObligations": latest_h["obligations"],
                "latestDisbursements": latest_h["disbursements"],
                "latestObligationRatePct": latest_h["obligationRatePct"],
                "latestDisbursementRatePct": latest_h["disbursementRatePct"],
                "latestDisallowances": latest_h["disallowances"],
                "latestPpe": latest_h["ppe"],
                "latestOpinions": latest_h["opinions"],
                "latestFindingsCount": latest_h["findingsCount"],
                "assetsCagr": assets_cagr,
            }
        )

    index_entries.sort(
        key=lambda x: (
            0 if x["isActive"] else 1,
            -(x["latestAllotments"] or x["latestAssets"] or 0.0),
        )
    )
    index_payload = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "count": len(index_entries),
        "activeCount": sum(1 for x in index_entries if x["isActive"]),
        "departments": index_entries,
    }
    OUT_INDEX.write_text(json.dumps(index_payload, separators=(",", ":")), encoding="utf-8")

    sizes = sorted(((p.stat().st_size / 1024.0, p.name) for p in OUT_DIR.glob("*.json")), reverse=True)
    print(f"Wrote {OUT_INDEX} ({OUT_INDEX.stat().st_size / 1024.0:.1f} KB) with {len(index_entries)} departments ({index_payload['activeCount']} active)")
    print(f"Wrote {len(sizes)} dossier JSONs in {OUT_DIR}; top 5 sizes: {[(n, f'{s:.1f} KB') for s, n in sizes[:5]]}")
    conn.close()


if __name__ == "__main__":
    main()

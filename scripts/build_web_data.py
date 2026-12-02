#!/usr/bin/env python3
"""
Build compact, static JSON bundles for the BetterGov.ph LGU Financial Statements
Explorer (`web/public/data/`) from `data/lgu_financials.sqlite`.

Outputs:
  - web/public/data/overview.json
  - web/public/data/directory.json
  - web/public/data/regions/<REGION_CODE>.json  (18 canonical regions)
  - web/public/data/years/<YEAR>.json           (CY 2002-2025)
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sqlite3
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


CANONICAL_REGIONS = [
    ("NCR", "National Capital Region", "NCR", "Luzon"),
    ("CAR", "Cordillera Administrative Region", "CAR", "Luzon"),
    ("R01", "Ilocos Region (Region I)", "Region I", "Luzon"),
    ("R02", "Cagayan Valley (Region II)", "Region II", "Luzon"),
    ("R03", "Central Luzon (Region III)", "Region III", "Luzon"),
    ("R04A", "CALABARZON (Region IV-A)", "Region IV-A", "Luzon"),
    ("R04B", "MIMAROPA Region (Region IV-B)", "Region IV-B", "Luzon"),
    ("R05", "Bicol Region (Region V)", "Region V", "Luzon"),
    ("R06", "Western Visayas (Region VI)", "Region VI", "Visayas"),
    ("R07", "Central Visayas (Region VII)", "Region VII", "Visayas"),
    ("R08", "Eastern Visayas (Region VIII)", "Region VIII", "Visayas"),
    ("NIR", "Negros Island Region", "NIR", "Visayas"),
    ("R09", "Zamboanga Peninsula (Region IX)", "Region IX", "Mindanao"),
    ("R10", "Northern Mindanao (Region X)", "Region X", "Mindanao"),
    ("R11", "Davao Region (Region XI)", "Region XI", "Mindanao"),
    ("R12", "SOCCSKSARGEN (Region XII)", "Region XII", "Mindanao"),
    ("R13", "Caraga (Region XIII)", "Region XIII", "Mindanao"),
    ("BARMM", "Bangsamoro Autonomous Region in Muslim Mindanao", "BARMM", "Mindanao"),
]

VALID_CANON_REGIONS = {c[0] for c in CANONICAL_REGIONS}


def slugify(text: str) -> str:
    s = (text or "").lower()
    s = (
        s.replace("ñ", "n")
        .replace("á", "a")
        .replace("é", "e")
        .replace("í", "i")
        .replace("ó", "o")
        .replace("ú", "u")
    )
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


def r2(val: Optional[float]) -> Optional[float]:
    if val is None:
        return None
    if abs(val) < 0.005:
        return 0.0
    return round(val, 2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build static JSON bundles for web explorer")
    parser.add_argument("--db", default="data/lgu_financials.sqlite")
    parser.add_argument("--out", default="web/public/data")
    args = parser.parse_args()

    out_dir = Path(args.out)
    (out_dir / "regions").mkdir(parents=True, exist_ok=True)
    (out_dir / "years").mkdir(parents=True, exist_ok=True)
    (out_dir / "findings").mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    # 1. Load all LGUs & group physical entities across spelling/status variants
    lgu_rows = conn.execute(
        """
        SELECT l.*,
               (SELECT MAX(fiscal_year) FROM lgu_financial_profiles fp WHERE fp.lgu_id = l.lgu_id) AS max_fp_yr,
               (SELECT COUNT(*) FROM lgu_financial_profiles fp WHERE fp.lgu_id = l.lgu_id) AS fp_cnt
        FROM lgus l
        WHERE l.lgu_type IN ('province', 'city', 'municipality')
          AND TRIM(l.canonical_name) != ''
        """
    ).fetchall()

    # Entity key: PSGC code if present (unifies spelling variants + municipality->city promotions),
    # else (lgu_type, lower_province, lower_name)
    groups: Dict[str, List[sqlite3.Row]] = defaultdict(list)
    for r in lgu_rows:
        psgc = (r["psgc_code"] or "").strip()
        if psgc:
            key = f"psgc:{psgc}"
        else:
            key = f"raw:{r['lgu_type']}:{slugify(r['province_name'])}:{slugify(r['canonical_name'])}"
        groups[key].append(r)

    lgu_id_to_entity_key: Dict[int, str] = {}
    entities: Dict[str, dict] = {}
    used_slugs: set = set()

    TYPE_PRIORITY = {"city": 3, "province": 3, "municipality": 2}

    def pick_primary(rows: List[sqlite3.Row]) -> sqlite3.Row:
        return max(
            rows,
            key=lambda x: (
                int(x["max_fp_yr"] or 0),
                TYPE_PRIORITY.get(x["lgu_type"], 0),
                int(x["fp_cnt"] or 0),
                1 if x["province_name"] else 0,
                -len(x["canonical_name"]),
            ),
        )

    for gkey, members in groups.items():
        prim = pick_primary(members)
        reg = prim["current_region_code"]
        if reg not in VALID_CANON_REGIONS:
            # Map historical R04/ARMM fallback cleanly if any
            reg = "BARMM" if reg == "ARMM" else "R04A" if reg == "R04" else "NCR"

        ltype = prim["lgu_type"]
        cname = prim["canonical_name"]
        pname = prim["province_name"] or ""
        # Ensure clean display name if prefix-bleed survived
        if len(cname) > 45 and re.match(r"^(?:Internal|Allotment|Collections)\b", cname, re.I):
            m_clean = re.search(r".*\b(?:Income|Allotment)\s+([A-Z][A-Za-z\.\-\s]+)$", cname)
            if m_clean:
                cname = m_clean.group(1).strip()

        base_slug_parts = [ltype if ltype != "municipality" else "mun", cname]
        if ltype != "province" and pname:
            base_slug_parts.append(pname)
        base_slug = slugify("-".join(base_slug_parts)) or f"lgu-{prim['lgu_id']}"
        slug = base_slug
        n_idx = 2
        while slug in used_slugs:
            slug = f"{base_slug}-{n_idx}"
            n_idx += 1
        used_slugs.add(slug)

        for m in members:
            lgu_id_to_entity_key[m["lgu_id"]] = gkey

        entities[gkey] = {
            "gkey": gkey,
            "lguId": prim["lgu_id"],
            "slug": slug,
            "type": ltype,
            "name": cname,
            "province": pname,
            "region": reg,
            "psgc": prim["psgc_code"] or None,
            "corrCode": prim["psgc_correspondence_code"] or None,
            "incomeClass": prim["income_class"] or None,
            "cityClass": prim["city_class"] or None,
            "islandGroup": prim["island_group"] or None,
            "pop2015": prim["pop_2015"],
            "pop2020": prim["pop_2020"],
            "pop2024": prim["pop_2024"],
            "financials": {},       # fy -> rec
            "historicalItems": {},  # fy -> rec
            "barangays": {},        # fy -> rec
            "opinions": {},         # fy -> rec
        }

    # 2. Load lgu_financial_profiles and attach to entities
    fp_rows = conn.execute(
        """
        SELECT fp.*
        FROM lgu_financial_profiles fp
        ORDER BY fp.fiscal_year ASC, fp.has_submitted_fs DESC, COALESCE(fp.assets_php, -1) DESC
        """
    ).fetchall()

    for r in fp_rows:
        gkey = lgu_id_to_entity_key.get(r["lgu_id"])
        if not gkey:
            continue
        ent = entities[gkey]
        fy = int(r["fiscal_year"])
        # Prefer submitted or non-null record if duplicate within merged PSGC group
        prev = ent["financials"].get(fy)
        if prev is not None and (prev["submitted"] == 1 or r["has_submitted_fs"] == 0):
            continue
        ent["financials"][fy] = {
            "fy": fy,
            "lguType": r["lgu_type"],
            "repReg": r["reported_region_code"],
            "std": r["accounting_standard"],
            "unit": r["reported_unit"],
            "revInclTransfers": r["revenue_includes_transfers"],
            "submitted": r["has_submitted_fs"],
            "assets": r2(r["assets_php"]),
            "liabilities": r2(r["liabilities_php"]),
            "equity": r2(r["equity_php"]),
            "revenue": r2(r["revenue_php"]),
            "expenses": r2(r["expenses_php"]),
            "subsidies": r2(r["net_financial_assistance_subsidy_php"]),
            "nonOp": r2(r["net_other_non_operating_income_php"]),
            "surplus": r2(r["surplus_deficit_php"]),
            "cashBeg": r2(r["cash_beginning_php"]),
            "netCf": r2(r["net_cash_flow_php"]),
            "cashEnd": r2(r["cash_ending_php"]),
            "eqDiff": r2(r["equity_check_diff_php"]),
            "surDiff": r2(r["surplus_check_diff_php"]),
            "cashDiff": r2(r["cash_check_diff_php"]),
            "sourceFile": r["source_file"],
            "sourcePage": r["source_page"],
        }

    # Keep only entities that actually have at least 1 financial profile row
    active_entities = {k: v for k, v in entities.items() if v["financials"]}

    # 3. Load lgu_historical_line_items (2002-2007)
    hist_rows = conn.execute("SELECT * FROM lgu_historical_line_items").fetchall()
    for r in hist_rows:
        gkey = lgu_id_to_entity_key.get(r["lgu_id"])
        if not gkey or gkey not in active_entities:
            continue
        fy = int(r["fiscal_year"])
        if fy in active_entities[gkey]["historicalItems"]:
            continue
        active_entities[gkey]["historicalItems"][fy] = {
            "cash": r2(r["cash_php"]),
            "receivables": r2(r["receivables_php"]),
            "inventories": r2(r["inventories_php"]),
            "totalCurrentAssets": r2(r["total_current_assets_php"]),
            "investments": r2(r["investments_php"]),
            "ppe": r2(r["ppe_php"]),
            "otherAssets": r2(r["other_assets_php"]),
            "currentLiab": r2(r["current_liabilities_php"]),
            "ltLiab": r2(r["long_term_liabilities_php"]),
            "totalLiabExclDef": r2(r["total_liabilities_excl_deferred_php"]),
            "deferredCredits": r2(r["deferred_credits_php"]),
            "ira": r2(r["ira_php"]),
            "propertyTax": r2(r["property_tax_php"]),
            "otherLocalTaxes": r2(r["other_local_taxes_php"]),
            "serviceBusinessIncome": r2(r["service_business_income_php"]),
            "personalServices": r2(r["personal_services_php"]),
            "mooe": r2(r["mooe_php"]),
            "finExpenses": r2(r["financial_expenses_php"]),
            "subsidiesFrom": r2(r["subsidies_from_php"]),
            "subsidiesTo": r2(r["subsidies_to_php"]),
            "cashOp": r2(r["cash_operating_net_php"]),
            "cashInv": r2(r["cash_investing_net_php"]),
            "cashFin": r2(r["cash_financing_net_php"]),
        }

    # 4. Load barangay_financial_profiles (2010-2025) mapped to parent city/municipality
    brgy_rows = conn.execute("SELECT * FROM barangay_financial_profiles ORDER BY fiscal_year ASC").fetchall()
    brgy_national: Dict[int, dict] = defaultdict(
        lambda: {
            "parentCount": 0,
            "totalBrgys": 0,
            "withFs": 0,
            "assets": 0.0,
            "liabilities": 0.0,
            "equity": 0.0,
            "revenue": 0.0,
            "expenses": 0.0,
            "surplus": 0.0,
        }
    )
    brgy_year_rows: Dict[int, list] = defaultdict(list)

    for r in brgy_rows:
        fy = int(r["fiscal_year"])
        bn = brgy_national[fy]
        bn["parentCount"] += 1
        bn["totalBrgys"] += int(r["total_barangays"] or 0)
        bn["withFs"] += int(r["barangays_with_fs"] or 0)
        bn["assets"] += float(r["assets_php"] or 0)
        bn["liabilities"] += float(r["liabilities_php"] or 0)
        bn["equity"] += float(r["equity_php"] or 0)
        bn["revenue"] += float(r["revenue_php"] or 0)
        bn["expenses"] += float(r["expenses_php"] or 0)
        bn["surplus"] += float(r["surplus_deficit_php"] or 0)

        gkey = lgu_id_to_entity_key.get(r["lgu_id"]) if r["lgu_id"] else None
        parent_slug = active_entities[gkey]["slug"] if (gkey and gkey in active_entities) else None
        if gkey and gkey in active_entities:
            active_entities[gkey]["barangays"][fy] = {
                "fy": fy,
                "totalBrgys": r["total_barangays"],
                "withFs": r["barangays_with_fs"],
                "subRate": r["submission_rate_pct"],
                "assets": r2(r["assets_php"]),
                "liabilities": r2(r["liabilities_php"]),
                "equity": r2(r["equity_php"]),
                "revenue": r2(r["revenue_php"]),
                "expenses": r2(r["expenses_php"]),
                "surplus": r2(r["surplus_deficit_php"]),
            }
        brgy_year_rows[fy].append([
            parent_slug,
            r["raw_lgu_name"],
            r["province_name"],
            r["canonical_region_code"],
            r["total_barangays"],
            r["barangays_with_fs"],
            r["submission_rate_pct"],
            r2(r["assets_php"]),
            r2(r["revenue_php"]),
            r2(r["expenses_php"]),
            r2(r["surplus_deficit_php"]),
        ])

    # 5. Load lgu_audit_opinions (2008-2010, 2012, 2018-2025)
    op_rows = conn.execute("SELECT * FROM lgu_audit_opinions ORDER BY fiscal_year ASC").fetchall()
    opinions_by_year_map: Dict[int, dict] = {}
    opinions_by_region_2025: Dict[str, Counter] = defaultdict(Counter)

    for r in op_rows:
        fy = int(r["fiscal_year"])
        op = r["audit_opinion"]
        ltype = r["lgu_type"]
        creg = r["canonical_region_code"]
        if fy not in opinions_by_year_map:
            opinions_by_year_map[fy] = {
                "year": fy,
                "total": 0,
                "Unmodified": 0,
                "Qualified": 0,
                "Adverse": 0,
                "Disclaimer": 0,
                "Not Audited": 0,
            }
        opinions_by_year_map[fy]["total"] += 1
        opinions_by_year_map[fy][op] = opinions_by_year_map[fy].get(op, 0) + 1
        if fy == 2025 and ltype in ("province", "city", "municipality"):
            opinions_by_region_2025[creg][op] += 1

        gkey = lgu_id_to_entity_key.get(r["lgu_id"])
        if gkey and gkey in active_entities:
            active_entities[gkey]["opinions"][fy] = {
                "fy": fy,
                "opinion": op,
                "rawOpinion": r["raw_opinion"],
                "sourceFile": r["source_file"],
                "sourcePage": r["source_page"],
            }

    # 5b. Load lgu_audit_findings (CY 2017-2025) grouped per region/slug/year
    findings_by_region: Dict[str, Dict[str, Dict[str, List[dict]]]] = {
        code: {} for code, *_ in CANONICAL_REGIONS
    }
    findings_cat_counts: Counter = Counter()
    findings_year_counts: Counter = Counter()
    findings_entity_keys: set = set()
    findings_count_by_entity_year: Dict[Tuple[str, int], int] = defaultdict(int)
    total_findings_count = 0

    try:
        find_rows = conn.execute(
            """
            SELECT fiscal_year, lgu_id, audit_opinion, finding_order, category,
                   finding_text, amount_mentioned_php, source_page
            FROM lgu_audit_findings
            ORDER BY fiscal_year ASC, finding_order ASC
            """
        ).fetchall()
    except sqlite3.OperationalError:
        find_rows = []

    for r in find_rows:
        gkey = lgu_id_to_entity_key.get(r["lgu_id"])
        if not gkey or gkey not in active_entities:
            continue
        ent = active_entities[gkey]
        fy = int(r["fiscal_year"])
        reg = ent["region"]
        slug = ent["slug"]
        if slug not in findings_by_region[reg]:
            findings_by_region[reg][slug] = {}
        fy_key = str(fy)
        if fy_key not in findings_by_region[reg][slug]:
            findings_by_region[reg][slug][fy_key] = []
        findings_by_region[reg][slug][fy_key].append({
            "cat": r["category"],
            "text": r["finding_text"],
            "amt": r2(r["amount_mentioned_php"]),
            "pg": r["source_page"],
        })
        total_findings_count += 1
        findings_cat_counts[r["category"]] += 1
        findings_year_counts[fy] += 1
        findings_entity_keys.add(gkey)
        findings_count_by_entity_year[(gkey, fy)] += 1

    findings_summary_payload = {
        "totalFindings": total_findings_count,
        "yearsCovered": sorted(findings_year_counts.keys()),
        "lguCountWithFindings": len(findings_entity_keys),
        "byCategory": [
            {"category": cat, "count": cnt}
            for cat, cnt in findings_cat_counts.most_common()
        ],
        "byYear": [
            {"year": yr, "count": findings_year_counts[yr]}
            for yr in sorted(findings_year_counts.keys())
        ],
    }

    # 6. Compute per-entity directory summaries, CAGRs, and SQL-backed national/regional rollups
    # Use SQL views directly on DB for exact 100% reconciliation with verification_summary.json!
    nat_rows = conn.execute(
        """
        SELECT fp.fiscal_year, l.lgu_type, fp.accounting_standard,
               COUNT(*) AS lgu_count,
               SUM(fp.has_submitted_fs) AS submitted_count,
               SUM(COALESCE(fp.assets_php, 0)) AS assets,
               SUM(COALESCE(fp.liabilities_php, 0)) AS liabilities,
               SUM(COALESCE(fp.equity_php, 0)) AS equity,
               SUM(COALESCE(fp.revenue_php, 0)) AS revenue,
               SUM(COALESCE(fp.expenses_php, 0)) AS expenses,
               SUM(COALESCE(fp.net_financial_assistance_subsidy_php, 0)) AS subsidies,
               SUM(COALESCE(fp.net_other_non_operating_income_php, 0)) AS non_op,
               SUM(COALESCE(fp.surplus_deficit_php, 0)) AS surplus,
               SUM(COALESCE(fp.cash_ending_php, 0)) AS cash_end
        FROM lgu_financial_profiles fp
        JOIN lgus l ON l.lgu_id = fp.lgu_id
        WHERE l.lgu_type IN ('province', 'city', 'municipality')
        GROUP BY fp.fiscal_year, l.lgu_type, fp.accounting_standard
        ORDER BY fp.fiscal_year
        """
    ).fetchall()

    national_by_year: Dict[int, dict] = {}
    for fy in range(2002, 2026):
        bn = brgy_national.get(fy)
        national_by_year[fy] = {
            "year": fy,
            "std": "NGAS",
            "all": {"lguCount": 0, "submittedCount": 0, "assets": 0.0, "liabilities": 0.0, "equity": 0.0, "revenue": 0.0, "expenses": 0.0, "subsidies": 0.0, "nonOp": 0.0, "surplus": 0.0, "cashEnd": 0.0},
            "province": {"lguCount": 0, "submittedCount": 0, "assets": 0.0, "liabilities": 0.0, "equity": 0.0, "revenue": 0.0, "expenses": 0.0, "surplus": 0.0},
            "city": {"lguCount": 0, "submittedCount": 0, "assets": 0.0, "liabilities": 0.0, "equity": 0.0, "revenue": 0.0, "expenses": 0.0, "surplus": 0.0},
            "municipality": {"lguCount": 0, "submittedCount": 0, "assets": 0.0, "liabilities": 0.0, "equity": 0.0, "revenue": 0.0, "expenses": 0.0, "surplus": 0.0},
            "barangay": {
                "parentCount": bn["parentCount"] if bn else 0,
                "totalBrgys": bn["totalBrgys"] if bn else 0,
                "withFs": bn["withFs"] if bn else 0,
                "assets": round(bn["assets"], 2) if bn else 0.0,
                "liabilities": round(bn["liabilities"], 2) if bn else 0.0,
                "equity": round(bn["equity"], 2) if bn else 0.0,
                "revenue": round(bn["revenue"], 2) if bn else 0.0,
                "expenses": round(bn["expenses"], 2) if bn else 0.0,
                "surplus": round(bn["surplus"], 2) if bn else 0.0,
            },
        }

    for r in nat_rows:
        fy = int(r["fiscal_year"])
        lt = r["lgu_type"]
        nb = national_by_year[fy]
        nb["std"] = r["accounting_standard"]
        for k in ("lguCount", "submittedCount"):
            col = "lgu_count" if k == "lguCount" else "submitted_count"
            nb[lt][k] += int(r[col] or 0)
            nb["all"][k] += int(r[col] or 0)
        for fld in ("assets", "liabilities", "equity", "revenue", "expenses", "surplus"):
            nb[lt][fld] = round(nb[lt][fld] + float(r[fld] or 0), 2)
            nb["all"][fld] = round(nb["all"][fld] + float(r[fld] or 0), 2)
        nb["all"]["subsidies"] = round(nb["all"]["subsidies"] + float(r["subsidies"] or 0), 2)
        nb["all"]["nonOp"] = round(nb["all"]["nonOp"] + float(r["non_op"] or 0), 2)
        nb["all"]["cashEnd"] = round(nb["all"]["cashEnd"] + float(r["cash_end"] or 0), 2)

    reg_sql_rows = conn.execute(
        """
        SELECT fp.canonical_region_code AS reg, fp.fiscal_year AS fy, l.lgu_type,
               COUNT(*) AS cnt,
               SUM(COALESCE(fp.assets_php, 0)) AS assets,
               SUM(COALESCE(fp.liabilities_php, 0)) AS liabilities,
               SUM(COALESCE(fp.equity_php, 0)) AS equity,
               SUM(COALESCE(fp.revenue_php, 0)) AS revenue,
               SUM(COALESCE(fp.expenses_php, 0)) AS expenses,
               SUM(COALESCE(fp.surplus_deficit_php, 0)) AS surplus
        FROM lgu_financial_profiles fp
        JOIN lgus l ON l.lgu_id = fp.lgu_id
        WHERE l.lgu_type IN ('province', 'city', 'municipality')
        GROUP BY fp.canonical_region_code, fp.fiscal_year, l.lgu_type
        ORDER BY fp.canonical_region_code, fp.fiscal_year
        """
    ).fetchall()

    regional_by_year: Dict[str, Dict[int, dict]] = defaultdict(dict)
    regional_tier_by_year: Dict[str, Dict[str, Dict[int, dict]]] = defaultdict(lambda: defaultdict(dict))
    for r in reg_sql_rows:
        reg = r["reg"]
        fy = int(r["fy"])
        lt = r["lgu_type"]
        if fy not in regional_by_year[reg]:
            regional_by_year[reg][fy] = {
                "year": fy, "lguCount": 0, "assets": 0.0, "liabilities": 0.0,
                "equity": 0.0, "revenue": 0.0, "expenses": 0.0, "surplus": 0.0,
            }
        agg = regional_by_year[reg][fy]
        agg["lguCount"] += int(r["cnt"] or 0)
        for fld in ("assets", "liabilities", "equity", "revenue", "expenses", "surplus"):
            agg[fld] = round(agg[fld] + float(r[fld] or 0), 2)
        regional_tier_by_year[reg][lt][fy] = {
            "year": fy,
            "lguCount": int(r["cnt"] or 0),
            "assets": round(float(r["assets"] or 0), 2),
            "liabilities": round(float(r["liabilities"] or 0), 2),
            "equity": round(float(r["equity"] or 0), 2),
            "revenue": round(float(r["revenue"] or 0), 2),
            "expenses": round(float(r["expenses"] or 0), 2),
            "surplus": round(float(r["surplus"] or 0), 2),
        }

    regions_meta = []
    for code, name, short_name, island in CANONICAL_REGIONS:
        r2025 = regional_by_year[code].get(2025, {})
        ops25 = opinions_by_region_2025[code]
        op_tot = sum(ops25.values())
        unmod_rate = round((ops25.get("Unmodified", 0) / op_tot) * 100, 1) if op_tot > 0 else 0.0
        regions_meta.append({
            "code": code,
            "name": name,
            "shortName": short_name,
            "islandGroup": island,
            "latestLguCount": r2025.get("lguCount", 0),
            "latestAssets": r2025.get("assets", 0.0),
            "latestRevenue": r2025.get("revenue", 0.0),
            "latestEquity": r2025.get("equity", 0.0),
            "unmodifiedRate2025": unmod_rate,
        })

    # 7. Peer benchmarks & directory rows
    directory_rows: List[list] = []
    peer_buckets: Dict[Tuple[str, str], Dict[str, List[float]]] = defaultdict(
        lambda: {"assetsPc": [], "revPc": [], "debtRatio": []}
    )
    year_lgu_rows: Dict[int, list] = defaultdict(list)

    top_candidates = {"province": [], "city": [], "municipality": [], "perCapita": []}

    for gkey, ent in active_entities.items():
        fins_sorted = [ent["financials"][fy] for fy in sorted(ent["financials"].keys())]
        first_fin = next((f for f in fins_sorted if f["submitted"] == 1 and (f["assets"] or 0) > 0), fins_sorted[0])
        latest_fin = next((f for f in reversed(fins_sorted) if f["submitted"] == 1), fins_sorted[-1])

        latest_yr = latest_fin["fy"]
        latest_assets = latest_fin["assets"]
        latest_liab = latest_fin["liabilities"]
        latest_eq = latest_fin["equity"]
        latest_rev = latest_fin["revenue"]
        latest_exp = latest_fin["expenses"]
        latest_sur = latest_fin["surplus"]

        cagr = None
        if first_fin["fy"] < latest_yr and (first_fin["assets"] or 0) > 0 and (latest_assets or 0) > 0:
            span = latest_yr - first_fin["fy"]
            if span >= 3:
                cagr = round((math.pow(latest_assets / first_fin["assets"], 1.0 / span) - 1.0) * 100.0, 2)

        op_years = sorted(ent["opinions"].keys())
        latest_op = ent["opinions"][op_years[-1]]["opinion"] if op_years else None
        latest_findings_cnt = (
            0
            if (not op_years or latest_op == "Unmodified")
            else findings_count_by_entity_year.get((gkey, op_years[-1]), 0)
        )

        pop24 = ent["pop2024"] or ent["pop2020"] or ent["pop2015"]
        if latest_yr >= 2023 and pop24 and pop24 >= 1000 and latest_assets and latest_assets > 0:
            apc = round(latest_assets / pop24, 2)
            rpc = round((latest_rev or 0) / pop24, 2)
            dr = round(((latest_liab or 0) / latest_assets) * 100.0, 2)
            ic_key = re.sub(r"\*$", "", (ent["incomeClass"] or "All").strip()) or "All"
            for bk in ((ent["type"], ic_key), (ent["type"], "All")):
                peer_buckets[bk]["assetsPc"].append(apc)
                peer_buckets[bk]["revPc"].append(rpc)
                peer_buckets[bk]["debtRatio"].append(dr)

        directory_rows.append([
            ent["lguId"],
            ent["slug"],
            ent["type"],
            ent["name"],
            ent["province"],
            ent["region"],
            ent["psgc"],
            ent["incomeClass"],
            ent["cityClass"],
            ent["islandGroup"],
            pop24,
            latest_yr,
            latest_assets,
            latest_liab,
            latest_eq,
            latest_rev,
            latest_exp,
            latest_sur,
            latest_op,
            len(fins_sorted),
            cagr,
            latest_findings_cnt,
        ])

        # Highlight pools
        if latest_fin["fy"] == 2025 and latest_assets:
            top_candidates[ent["type"]].append({
                "slug": ent["slug"],
                "name": ent["name"],
                "province": ent["province"],
                "region": ent["region"],
                "type": ent["type"],
                "cityClass": ent["cityClass"],
                "incomeClass": ent["incomeClass"],
                "pop": pop24,
                "assets": latest_assets,
                "revenue": latest_rev,
                "equity": latest_eq,
                "opinion": latest_op,
            })
            if pop24 and pop24 >= 1000 and ent["type"] in ("city", "municipality"):
                top_candidates["perCapita"].append({
                    "slug": ent["slug"],
                    "name": ent["name"],
                    "province": ent["province"],
                    "region": ent["region"],
                    "type": ent["type"],
                    "incomeClass": ent["incomeClass"],
                    "pop": pop24,
                    "assets": latest_assets,
                    "assetsPerCapita": round(latest_assets / pop24, 2),
                    "revenuePerCapita": round((latest_rev or 0) / pop24, 2),
                })

        # Add yearly snapshot rows
        for f in fins_sorted:
            fy = f["fy"]
            pop_ref = (
                (ent["pop2015"] or ent["pop2020"] or ent["pop2024"])
                if fy <= 2017
                else (ent["pop2020"] or ent["pop2024"] or ent["pop2015"])
                if fy <= 2022
                else (ent["pop2024"] or ent["pop2020"] or ent["pop2015"])
            )
            op_fy = ent["opinions"].get(fy, {}).get("opinion")
            year_lgu_rows[fy].append([
                ent["slug"],
                ent["type"],
                ent["name"],
                ent["province"],
                ent["region"],
                ent["incomeClass"],
                pop_ref,
                f["assets"],
                f["liabilities"],
                f["equity"],
                f["revenue"],
                f["expenses"],
                f["surplus"],
                f["cashEnd"],
                f["submitted"],
                op_fy,
            ])

    # Sort directory by latestAssets desc
    directory_rows.sort(key=lambda r: (r[12] or -1), reverse=True)

    peer_benchmarks = {}
    for (lt, ic), vals in peer_buckets.items():
        if vals["assetsPc"]:
            peer_benchmarks[f"{lt}:{ic}"] = {
                "count": len(vals["assetsPc"]),
                "medianAssetsPc": round(statistics.median(vals["assetsPc"]), 2),
                "medianRevPc": round(statistics.median(vals["revPc"]), 2),
                "medianDebtRatio": round(statistics.median(vals["debtRatio"]), 2),
            }

    overview_payload = {
        "years": list(range(2002, 2026)),
        "latestYear": 2025,
        "entityCount": len(active_entities),
        "nationalByYear": [national_by_year[y] for y in range(2002, 2026)],
        "regionsMeta": regions_meta,
        "regionalByYear": {
            reg: [regional_by_year[reg][y] for y in sorted(regional_by_year[reg].keys())]
            for reg, *_ in CANONICAL_REGIONS
        },
        "opinionsByYear": [opinions_by_year_map[y] for y in sorted(opinions_by_year_map.keys())],
        "findingsSummary": findings_summary_payload,
        "peerBenchmarks": peer_benchmarks,
        "highlights": {
            "topProvinces": sorted(top_candidates["province"], key=lambda x: x["assets"], reverse=True)[:10],
            "topCities": sorted(top_candidates["city"], key=lambda x: x["assets"], reverse=True)[:10],
            "topMunicipalities": sorted(top_candidates["municipality"], key=lambda x: x["assets"], reverse=True)[:10],
            "topPerCapita": sorted(top_candidates["perCapita"], key=lambda x: x["assetsPerCapita"], reverse=True)[:10],
        },
    }

    (out_dir / "overview.json").write_text(
        json.dumps(overview_payload, separators=(",", ":")), encoding="utf-8"
    )
    (out_dir / "directory.json").write_text(
        json.dumps({"columns": [
            "lguId", "slug", "type", "name", "province", "region", "psgc",
            "incomeClass", "cityClass", "islandGroup", "pop", "latestYear",
            "latestAssets", "latestLiabilities", "latestEquity", "latestRevenue",
            "latestExpenses", "latestSurplus", "latestOpinion", "yearsCount", "assetsCagr",
            "latestFindingsCount",
        ], "rows": directory_rows}, separators=(",", ":")),
        encoding="utf-8",
    )

    # 8. Write 18 per-region JSON bundles containing full LGU dossiers
    entities_by_region: Dict[str, dict] = defaultdict(dict)
    for ent in active_entities.values():
        entities_by_region[ent["region"]][ent["slug"]] = {
            "meta": {
                "lguId": ent["lguId"],
                "slug": ent["slug"],
                "type": ent["type"],
                "name": ent["name"],
                "province": ent["province"],
                "region": ent["region"],
                "psgc": ent["psgc"],
                "corrCode": ent["corrCode"],
                "incomeClass": ent["incomeClass"],
                "cityClass": ent["cityClass"],
                "islandGroup": ent["islandGroup"],
                "pop2015": ent["pop2015"],
                "pop2020": ent["pop2020"],
                "pop2024": ent["pop2024"],
            },
            "financials": [ent["financials"][fy] for fy in sorted(ent["financials"].keys())],
            "historicalItems": {str(fy): ent["historicalItems"][fy] for fy in sorted(ent["historicalItems"].keys())},
            "barangays": [ent["barangays"][fy] for fy in sorted(ent["barangays"].keys())],
            "opinions": [ent["opinions"][fy] for fy in sorted(ent["opinions"].keys())],
        }

    for code, name, short_name, island in CANONICAL_REGIONS:
        r_meta = next(m for m in regions_meta if m["code"] == code)
        tier_series = {
            lt: [regional_tier_by_year[code][lt][y] for y in sorted(regional_tier_by_year[code][lt].keys())]
            for lt in ("province", "city", "municipality")
            if regional_tier_by_year[code][lt]
        }
        reg_payload = {
            "region": r_meta,
            "byYear": [regional_by_year[code][y] for y in sorted(regional_by_year[code].keys())],
            "byTierYear": tier_series,
            "lgus": entities_by_region[code],
        }
        (out_dir / "regions" / f"{code}.json").write_text(
            json.dumps(reg_payload, separators=(",", ":")), encoding="utf-8"
        )
        (out_dir / "findings" / f"{code}.json").write_text(
            json.dumps(findings_by_region.get(code, {}), separators=(",", ":")), encoding="utf-8"
        )

    # 9. Write 24 per-year JSON bundles
    for fy in range(2002, 2026):
        rows = sorted(year_lgu_rows[fy], key=lambda x: (x[7] or -1), reverse=True)
        yr_payload = {
            "year": fy,
            "summary": national_by_year[fy],
            "lgus": rows,
            "barangays": sorted(brgy_year_rows.get(fy, []), key=lambda x: (x[7] or -1), reverse=True),
        }
        (out_dir / "years" / f"{fy}.json").write_text(
            json.dumps(yr_payload, separators=(",", ":")), encoding="utf-8"
        )

    conn.close()

    # Print bundle size audit
    total_bytes = sum(p.stat().st_size for p in out_dir.rglob("*.json"))
    largest = sorted(((p.stat().st_size, str(p.relative_to(out_dir))) for p in out_dir.rglob("*.json")), reverse=True)[:8]
    print(f"Built {len(active_entities)} unified LGU entities across 18 regions & 24 years.")
    print(f"Total JSON payload: {total_bytes / 1e6:.2f} MB")
    for sz, rel in largest:
        print(f"  {rel}: {sz / 1024:.1f} KB")


if __name__ == "__main__":
    main()

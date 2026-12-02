#!/usr/bin/env python3
"""
Parse 2002-2007 Aggregate Financial Statements from COA LGU AFR Volume III-B PDFs.

Covers:
  - Aggregate Balance Sheet (Left + Right spread pages, 2002-2007)
  - Aggregate Statement of Income and Expenses (Left + Right spread pages, 2002-2007)
  - Aggregate Statement of Cash Flows (Single-page tables, 2003-2007)

Populates:
  - source_reports
  - lgus & lgu_aliases
  - lgu_financial_profiles (normalized to exact PHP, scale_factor=1000, NGAS)
  - lgu_historical_line_items (2002-2007 detailed BS/I&E/CF accounts)
  - regional_summary_totals (COA Grand Totals & Regional Totals)
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_part3 as p3  # noqa: E402


# ---------------------------------------------------------------------------
# Region aliases extra for 2002-2007 (wrapped/shortened headers)
# ---------------------------------------------------------------------------

EXTRA_REGIONS: Dict[str, str] = {
    "NATIONAL CAPITAL REG": "NCR",
    "NATIONAL CAPITAL REGIO": "NCR",
    "CORDILLERA ADMINISTRATIVE R": "CAR",
    "CORDILLERA ADMINISTRATIVE REGIO": "CAR",
    "CORDILLERA ADM. REGION": "CAR",
    "AUTONOMOUS REGION IN MUSLIM MINDANAO": "BARMM",
    "AUTONOMOUS REGION OF MUSLIM MINDANAO": "BARMM",
    "AUTONOMOUS REGION IN MUSLIM": "BARMM",
    "AUTONOMOUS REGION IN": "BARMM",
    "REGION IV-A (CALABARZON)": "R04A",
    "REGION IV-B (MIMAROPA)": "R04B",
    "REGION XIII (CARAGA)": "R13",
}


def norm_region_2002(s: str) -> Optional[str]:
    u = p3.normalize_space(s).upper()
    if u in EXTRA_REGIONS and u != "REGION":
        return EXTRA_REGIONS[u]
    # Handle "REGION 1", "REGION 4-A", "REGION 4A", "REGION 13", etc.
    u_clean = re.sub(r"\s*\(.*?\)\s*$", "", u).strip()
    if u_clean in EXTRA_REGIONS and u_clean != "REGION":
        return EXTRA_REGIONS[u_clean]
    return p3.normalize_region_header(s)


# ---------------------------------------------------------------------------
# Page classification for 2002-2007 Volume III-B
# ---------------------------------------------------------------------------

def classify_2002_2007_page(page_text: str) -> Optional[Tuple[str, str]]:
    """
    Returns (stmt_type, tier) where:
      stmt_type in ('bs', 'ie', 'cf')
      tier in ('province', 'city', 'municipality')
    Excludes 'All Funds' consolidated national summary pages, 'By Class', 'By Unit', 'By Fund',
    and Schedules (which don't start with 'Aggregate ...').
    """
    lines = [p3.normalize_space(l) for l in page_text.splitlines()[:8] if l.strip()]
    if not lines:
        return None
    head = " | ".join(lines[:6]).upper()
    if "TABLE OF CONTENTS" in head or "ERRATA" in head:
        return None

    # Must be an Aggregate Balance Sheet / Statement of Income and Expenses / Statement of Cash Flows
    stmt = None
    if "AGGREGATE BALANCE SHEET" in head:
        stmt = "bs"
    elif "AGGREGATE STATEMENT OF INCOME" in head:
        stmt = "ie"
    elif "AGGREGATE STATEMENT OF CASH FLOW" in head:
        stmt = "cf"
    else:
        return None

    # Determine tier from title (first 2 lines)
    title = " ".join(lines[:3]).upper()
    if "PROVINCES" in title:
        return stmt, "province"
    if "CITIES" in title:
        return stmt, "city"
    if "MUNICIPALITIES" in title:
        return stmt, "municipality"
    return None


def detect_spread_side(stmt: str, page_text: str) -> str:
    if stmt == "cf":
        return "single"
    head = " ".join(page_text.splitlines()[:16]).upper()
    if stmt == "bs":
        if any(k in head for k in ("RECEIVABLES", "INVENTORIES", "PREPAID", "PREPAYMENTS", "TOTAL ASSETS")):
            return "left"
        if any(k in head for k in ("LIABILITIES", "EQUITY", "DEFERRED", "CREDITS")):
            return "right"
    if stmt == "ie":
        if any(k in head for k in ("INTERNAL REVENUE", "PROPERTY TAX", "OTHER TAXES", "TOTAL INCOME", "OPERATING INCOME", "PERMITS")):
            return "left"
        if any(k in head for k in ("PERSONAL SERVICES", "MOOE", "NET INCOME", "OPERATING EXPENSES", "SUBSIDIES")):
            return "right"
    return "unknown"


# ---------------------------------------------------------------------------
# Fixed-width X-coordinate column parser (handles blank zero cells!)
# ---------------------------------------------------------------------------

NUM_MATCH_RE = re.compile(
    r"(?:\(\s*[\d,]+(?:\.\d+)?\s*\)|-?[\d,]+(?:\.\d+)?|#+|(?<=\s)-(?=\s|$))"
)

HISTORICAL_HEADER_STOP = (
    "REPUBLIC OF THE PHILIPPINES",
    "AGGREGATE BALANCE SHEET",
    "AGGREGATE STATEMENT",
    "ALL FUNDS",
    "IN THOUSAND PESOS",
    "DECEMBER 31",
    "FOR THE YEAR ENDED",
    "LOCAL GOVERNMENT UNIT",
    "PARTICULARS",
    "REGION/CITY",
    "PROVINCE",
    "CASH RECEIVABLES",
    "MARKETABLE",
    "SECURITIES",
    "INVENTORIES",
    "PREPAID",
    "PREPAYMENTS",
    "OTHER CURRENT",
    "TOTAL CURRENT",
    "PROPERTY, PLANT",
    "AND EQUIPMENT",
    "INVESTMENTS",
    "OTHER ASSETS",
    "TOTAL ASSETS",
    "CURRENT LONG-TERM",
    "LIABILITIES",
    "DEFERRED CREDITS",
    "GOVERNMENT EQUITY",
    "PROJECT EQUITY",
    "TOTAL EQUITY",
    "SHARE FROM",
    "INTERNAL REVENUE",
    "TAX REVENUE",
    "GENERAL INCOME",
    "PERMITS",
    "LICENSES",
    "SERVICE INCOME",
    "BUSINESS INCOME",
    "PERSONAL SERVICES",
    "MOOE",
    "OPERATING EXPENSES",
    "INCOME FROM",
    "FINANCIAL EXPENSES",
    "SUBSIDIES",
    "EXTRAORDINARY",
    "EXTARORDINARY",
    "NET INCOME",
    "CASH FLOWS FROM",
    "INFLOW OUTFLOW",
    "CASH PROVIDED",
    "NET INCREASE",
    "BEGINNING OF",
    "END OF THE",
    "THE PERIOD",
    "AND PPE",
    "AND EQUITY",
    "(USED IN)",
    "OTHER TOTAL",
    "OTHER PROPERTY",
    "TOTAL LIABILITIES AND",
    "ASSETS PPE",
    "MENTS ASSETS",
    "GOVERNMENT",
    "LOCAL GOVERNMENT",
)


def is_hist_header_or_noise(s: str) -> bool:
    if not s:
        return True
    u = s.upper()
    if re.match(r"^(?:Page\s*)?\d+(?:\s+\d+)?$", u):
        return True
    if any(p in u for p in HISTORICAL_HEADER_STOP):
        return True
    if u in (
        "CASH", "RECEIVABLES", "EXPENSES", "ASSETS", "INCOME", "ALLOTMENT",
        "PROPERTY TAX", "TAXES ON", "GOODS AND", "SERVICES", "OTHER", "TAXES",
        "TOTAL", "UNITS", "INFLOW", "OUTFLOW", "NET", "IN CASH", "ITEMS",
        "ITEMS (NET)", "ITEMS NET", "FROM", "OPERATIONS", "COLLECTIONS",
        "COLLECTION", "LOCAL", "AND", "PERIOD", "BEFORE", "OPERATING",
    ):
        return True
    if s.startswith("*") or s.startswith("Note:") or "Differences in figures" in s:
        return True
    return False


def find_tokens_with_x(raw_line: str) -> Tuple[str, List[Tuple[str, int]]]:
    s = raw_line.replace("\u00ad", "-").replace("\u2013", "-").replace("\u2014", "-")
    s = re.sub(r"\(\s+([\d,\.]+)\s+\)", lambda m: f"({m.group(1)})", s)
    matches = []
    for m in NUM_MATCH_RE.finditer(s):
        tok = m.group(0).strip()
        # Ensure it's not part of a word like "Tawi-Tawi" or "I-A"
        before = s[m.start() - 1] if m.start() > 0 else " "
        after = s[m.end()] if m.end() < len(s) else " "
        if before != " " or (after != " " and after != "\n"):
            continue
        # Guard against lone number inside LGU label like "1" if followed by text later
        matches.append((tok, m.end(), m.start()))
    if not matches:
        return p3.normalize_space(s), []

    # Keep only trailing contiguous numeric region (to the right of label text)
    # Find rightmost non-numeric word in s
    # Actually, in 2002-2007 tables, labels are strictly on the left (< x=22..32), numbers on right.
    # Find the rightmost word containing letters (never match '.' or '(' inside numbers!)
    alpha_end = 0
    for wm in re.finditer(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ0-9\-\./'\(\)]*", s):
        alpha_end = wm.end()
    # Keep region numbers like "REGION 1", "REGION 13", "REGION 4-A" inside the label
    # ONLY when followed by whitespace/end (never match "REGION 9,548,209.4"!)
    m_reg = re.match(r"^\s*(?:SUB-)?REGION\s+\d+(?:-[AB])?(?=\s|$)", s, re.I)
    if m_reg:
        alpha_end = max(alpha_end, m_reg.end())

    col_toks = [(tok, end_x) for tok, end_x, start_x in matches if start_x >= alpha_end]
    label = p3.normalize_space(s[:alpha_end])
    return label, col_toks


def parse_tok_val(tok: str) -> Optional[float]:
    if not tok or tok == "-" or tok.startswith("#"):
        return None
    return p3.parse_number_token(tok)


def infer_column_centers(
    parsed_lines: List[Tuple[str, List[Tuple[str, int]]]],
    expected_cols: int,
    fallback_centers: Optional[List[float]],
) -> Optional[List[float]]:
    full_rows = [toks for _, toks in parsed_lines if len(toks) == expected_cols]
    if full_rows:
        centers = []
        for c in range(expected_cols):
            xs = sorted(r[c][1] for r in full_rows)
            centers.append(float(xs[len(xs) // 2]))
        return centers

    # Cluster all x positions on the page
    all_xs = sorted(ex for _, toks in parsed_lines for _, ex in toks)
    if not all_xs:
        return fallback_centers
    clusters: List[List[int]] = [[all_xs[0]]]
    for x in all_xs[1:]:
        if x - clusters[-1][-1] <= 5:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    c_means = [sum(cl) / len(cl) for cl in clusters]
    if len(c_means) == expected_cols:
        return c_means

    if fallback_centers and all_xs:
        # Align rightmost column of this page to fallback_centers[-1]
        shift = c_means[-1] - fallback_centers[-1]
        return [cx + shift for cx in fallback_centers]
    return fallback_centers


def map_tokens_to_columns(
    toks: List[Tuple[str, int]],
    centers: List[float],
) -> List[Optional[float]]:
    k = len(centers)
    row: List[Optional[float]] = [None] * k
    if len(toks) == k:
        return [parse_tok_val(t) for t, _ in toks]
    # Greedy monotonic assignment to nearest column center
    min_col = 0
    for tok, ex in toks:
        best_c = min_col
        best_d = float("inf")
        # Leave enough columns to the right? No, blanks can occur anywhere, just enforce monotonic order
        for c in range(min_col, k):
            d = abs(ex - centers[c])
            if d < best_d:
                best_d = d
                best_c = c
        row[best_c] = parse_tok_val(tok)
        min_col = best_c + 1
        if min_col >= k:
            break
    return row


# ---------------------------------------------------------------------------
# Parse a single page-side stream (e.g. BS-left, BS-right, IE-left, IE-right, CF)
# ---------------------------------------------------------------------------

def parse_side_pages(
    pages: List[Tuple[int, str]],
    tier: str,
    expected_cols: int,
) -> Tuple[List[dict], List[dict]]:
    """
    Returns (entity_rows, grand_total_rows).
    Each entity_row has:
      key=(canonical_province, canonical_lgu_name, reported_region),
      raw_name, row_vals (list of floats/None of length expected_cols), page
    """
    entity_rows: List[dict] = []
    grand_totals: List[dict] = []

    current_region: Optional[str] = None
    current_province: str = ""
    pending_wrap: str = ""
    fallback_centers: Optional[List[float]] = None

    for page_num, page_text in pages:
        raw_lines = page_text.splitlines()
        parsed_raw = []
        for rl in raw_lines:
            s = p3.normalize_space(rl)
            if is_hist_header_or_noise(s):
                continue
            lbl, toks = find_tokens_with_x(rl)
            parsed_raw.append((lbl, toks))

        centers = infer_column_centers(parsed_raw, expected_cols, fallback_centers)
        if centers and len([1 for _, t in parsed_raw if len(t) == expected_cols]) > 0:
            fallback_centers = centers

        for lbl, toks in parsed_raw:
            if not lbl and not toks:
                continue

            # Never merge stale header pending_wrap onto GRAND TOTAL or a Region line
            lbl_raw_u = lbl.upper()
            if lbl_raw_u in ("GRAND TOTAL", "GRANDTOTAL") or norm_region_2002(lbl) is not None:
                pending_wrap = ""
            # Handle wrapped 2nd line of region ("REGION" after "NATIONAL CAPITAL"/"CORDILLERA ADMINISTRATIVE", or "MUSLIM MINDANAO" after "AUTONOMOUS REGION IN")
            if lbl_raw_u in ("REGION", "MUSLIM MINDANAO", "MINDANAO") and pending_wrap:
                full_lbl = f"{pending_wrap} {lbl}".strip()
                pending_wrap = ""
            elif lbl_raw_u in ("MUSLIM MINDANAO", "MINDANAO") and current_region == "BARMM":
                pending_wrap = ""
                continue
            elif lbl_raw_u == "REGION" and current_region in ("NCR", "CAR"):
                pending_wrap = ""
                continue
            else:
                full_lbl = f"{pending_wrap} {lbl}".strip() if pending_wrap else lbl
                pending_wrap = ""

            # Check wrapped region/label lines (0 tokens)
            if len(toks) == 0:
                if full_lbl.upper() in ("MENTS", "ASSETS", "PPE", "EQUITY", "ASSETS PPE", "MENTS ASSETS"):
                    continue
                reg = norm_region_2002(full_lbl)
                if reg is not None:
                    current_region = reg
                    current_province = ""
                    # Remember if it was a partial prefix so wrapped "REGION" / "MUSLIM MINDANAO" on next line is ignored
                    if full_lbl.upper() in ("AUTONOMOUS REGION IN", "AUTONOMOUS REGION IN MUSLIM"):
                        continue
                    continue
                pending_wrap = full_lbl
                continue

            if centers is None:
                continue

            vals = map_tokens_to_columns(toks, centers)
            lbl_u = full_lbl.upper()

            if lbl_u in ("GRAND TOTAL", "GRANDTOTAL"):
                grand_totals.append({"page": page_num, "vals": vals})
                continue

            # Check if this row is a Region Total line
            reg = norm_region_2002(full_lbl)
            if reg is not None:
                current_region = reg
                current_province = ""
                continue

            reported_reg = current_region or "R01"

            # In Municipalities tables (except NCR), province headers carry province subtotals!
            if tier == "municipality" and reported_reg != "NCR":
                prov_cand = p3.normalize_province_name(full_lbl)
                # Detect province subtotal line:
                # 1) Exact match in PROVINCE_CURRENT_REGION / PROVINCE_ALIASES,
                # EXCEPT "Rizal", "Quezon", "Aurora", "Batanes", "Bulacan", "Tarlac", "Cavite", "Laguna", "Batangas", "Cebu", "Iloilo"
                #Wait! Some municipalities share names with provinces (e.g. Rizal in Kalinga/Nueva Ecija/Occ Mindoro/Palawan/Laguna/Cagayan,
                # Quezon in Bukidnon/Isabela/Nueva Vizcaya/Palawan/Quezon, Aurora in Isabela/Zamboanga del Sur, Bulacan in Bulacan? No, Bulakan!).
                # Distinguish Province header vs Municipality by:
                # - Province header occurs when province != current_province AND prov_cand's canonical region matches reported_reg (or R04)!
                # - Or indentation! In pdftotext -layout, Province headers are less indented than Municipalities, OR let's check both!
                is_prov_match = (
                    prov_cand in p3.PROVINCE_CURRENT_REGION
                    and prov_cand != current_province
                    and (
                        p3.PROVINCE_CURRENT_REGION[prov_cand] == reported_reg
                        or (reported_reg == "R04" and p3.PROVINCE_CURRENT_REGION[prov_cand] in ("R04A", "R04B"))
                        or (reported_reg in ("R06", "R07", "NIR") and p3.PROVINCE_CURRENT_REGION[prov_cand] == "NIR")
                    )
                )
                if is_prov_match:
                    current_province = prov_cand
                    continue

            canon_name = p3.canonicalize_lgu_name(full_lbl, tier, reported_reg)
            if tier == "province":
                prov_name = ""
            elif tier == "city":
                prov_name = p3.resolve_city_province(canon_name, reported_reg, "")
            else:
                prov_name = current_province

            canon_reg = p3.resolve_canonical_region(reported_reg, tier, prov_name, canon_name)
            entity_rows.append({
                "tier": tier,
                "reported_region": reported_reg,
                "canonical_region": canon_reg,
                "province_name": prov_name,
                "canonical_name": canon_name,
                "raw_name": p3.clean_lgu_raw_name(full_lbl),
                "vals": vals,
                "page": page_num,
            })

    return entity_rows, grand_totals


# ---------------------------------------------------------------------------
# Extract BS, IE, CF per year (2002-2007) and join into unified records
# ---------------------------------------------------------------------------

def extract_year_2002_2007(zip_path: Path, fy: int) -> Tuple[List[dict], List[dict], dict]:
    member = f"COA_LGU_AFR/{fy}_Volume_III-B.pdf"
    pages = p3.extract_pdf_pages(zip_path, member)

    # Group pages by (stmt, tier, side)
    streams: Dict[Tuple[str, str, str], List[Tuple[int, str]]] = defaultdict(list)
    for idx, ptext in enumerate(pages, 1):
        cls = classify_2002_2007_page(ptext)
        if not cls:
            continue
        stmt, tier = cls
        side = detect_spread_side(stmt, ptext)
        if side != "unknown":
            streams[(stmt, tier, side)].append((idx, ptext))

    # Expected col counts per (fy, stmt, side)
    bs_left_cols = 12 if fy == 2002 else 11
    bs_right_cols = 9 if fy == 2002 else (7 if fy <= 2004 else 6)
    ie_left_cols = 6 if fy == 2002 else 9
    ie_right_cols = 10 if fy <= 2005 else 11
    cf_cols = 12

    lgu_records: List[dict] = []
    gt_records: List[dict] = []
    stats: Dict[str, dict] = {}

    for tier in ("province", "city", "municipality"):
        bs_l, bs_l_gt = parse_side_pages(streams[("bs", tier, "left")], tier, bs_left_cols)
        bs_r, bs_r_gt = parse_side_pages(streams[("bs", tier, "right")], tier, bs_right_cols)
        ie_l, ie_l_gt = parse_side_pages(streams[("ie", tier, "left")], tier, ie_left_cols)
        ie_r, ie_r_gt = parse_side_pages(streams[("ie", tier, "right")], tier, ie_right_cols)
        cf_rows, cf_gt = ([], [])
        if fy >= 2003 and streams[("cf", tier, "single")]:
            cf_rows, cf_gt = parse_side_pages(streams[("cf", tier, "single")], tier, cf_cols)

        # Build lookup dicts keyed by (province_name, canonical_name, reported_region)
        # Note: use (province_name, canonical_name) since province disambiguates all munis & cities!
        def index_rows(rows: List[dict]) -> Dict[Tuple[str, str], dict]:
            d = {}
            for r in rows:
                k = (r["province_name"], r["canonical_name"])
                if k not in d:
                    d[k] = r
            return d

        d_bs_l = index_rows(bs_l)
        d_bs_r = index_rows(bs_r)
        d_ie_l = index_rows(ie_l)
        d_ie_r = index_rows(ie_r)
        d_cf = index_rows(cf_rows)

        all_keys = list(dict.fromkeys(list(d_bs_l.keys()) + list(d_ie_l.keys())))
        stats[tier] = {
            "bs_left": len(bs_l), "bs_right": len(bs_r),
            "ie_left": len(ie_l), "ie_right": len(ie_r),
            "cf": len(cf_rows), "joined": len(all_keys),
        }

        for k in all_keys:
            r_bl = d_bs_l.get(k)
            r_br = d_bs_r.get(k)
            r_il = d_ie_l.get(k)
            r_ir = d_ie_r.get(k)
            r_cf = d_cf.get(k)
            ref = r_bl or r_il or r_br or r_ir
            assert ref is not None

            def g(rec: Optional[dict], idx: int) -> Optional[float]:
                if not rec or idx >= len(rec["vals"]) or (-idx - 1 >= len(rec["vals"]) if idx < 0 else False):
                    return None
                v = rec["vals"][idx]
                return round(v * 1000.0, 2) if v is not None else None

            def nz(v: Optional[float]) -> Optional[float]:
                return 0.0 if v is None else v

            # Balance Sheet fields
            cash_bs = g(r_bl, 0)
            recv = g(r_bl, 1)
            inv = g(r_bl, 3 if fy == 2002 else 2)
            tot_curr_a = g(r_bl, -6)
            invest = g(r_bl, -5)
            ppe = g(r_bl, -4)
            other_a = g(r_bl, -2)
            tot_assets = g(r_bl, -1)

            curr_l = g(r_br, 0)
            lt_l = g(r_br, 1)
            tot_liab_excl_def = g(r_br, 3 if fy == 2002 else 2)
            def_cred = g(r_br, 4 if fy == 2002 else 3)
            tot_equity = g(r_br, -2)

            # Unified liabilities = total liabilities + deferred credits so Assets - Liabilities = Equity
            if tot_liab_excl_def is not None or def_cred is not None:
                unified_liab = round((tot_liab_excl_def or 0.0) + (def_cred or 0.0), 2)
            else:
                unified_liab = None

            # Income & Expenses fields
            ira = g(r_il, 0)
            prop_tax = g(r_il, 1)
            if fy == 2002:
                other_taxes = round((g(r_il, 2) or 0.0) + (g(r_il, 3) or 0.0), 2) if r_il else None
                svc_bus_inc = g(r_il, 4)
            else:
                other_taxes = round((g(r_il, 2) or 0.0) + (g(r_il, 3) or 0.0) + (g(r_il, 4) or 0.0), 2) if r_il else None
                svc_bus_inc = round((g(r_il, 5) or 0.0) + (g(r_il, 6) or 0.0) + (g(r_il, 7) or 0.0), 2) if r_il else None
            tot_income = g(r_il, -1)

            ps = g(r_ir, 0)
            mooe = g(r_ir, 1)
            tot_op_exp = g(r_ir, 2)
            fin_exp = g(r_ir, 4)
            if fy <= 2005:
                sub_net = g(r_ir, 6)
                sub_from = sub_net if (sub_net and sub_net > 0) else 0.0
                sub_to = -sub_net if (sub_net and sub_net < 0) else 0.0
            else:
                sub_from = g(r_ir, 6)
                sub_to = g(r_ir, 7)
                sub_net = round((sub_from or 0.0) - (sub_to or 0.0), 2) if r_ir else None

            net_income = g(r_ir, -1)
            # Unified expenses = Operating Expenses + Financial Expenses (and Subsidies To if grossed, or keep Subsidies separate in net_financial_assistance_subsidy_php!)
            # Look: In 2002-2007, Net Income = Total Operating Income - Total Operating Expenses - Financial Expenses + Net Subsidies + Extraordinary!
            # So setting revenue_php = tot_income, expenses_php = tot_op_exp + fin_exp, net_financial_assistance_subsidy_php = sub_net keeps exact accounting consistency!
            unified_exp = round((tot_op_exp or 0.0) + (fin_exp or 0.0), 2) if r_ir else None

            # Cash Flow fields (2003-2007)
            cf_op_net = g(r_cf, 2)
            cf_inv_net = g(r_cf, 5)
            cf_fin_net = g(r_cf, 8)
            cf_net = g(r_cf, 9)
            cf_beg = g(r_cf, 10)
            cf_end = g(r_cf, 11)

            has_fs = 1 if (tot_assets is not None or tot_income is not None) else 0
            eq_diff = round(tot_assets - unified_liab - tot_equity, 2) if (tot_assets is not None and unified_liab is not None and tot_equity is not None) else None
            sur_diff = round(((tot_income or 0.0) - (unified_exp or 0.0) + (sub_net or 0.0)) - net_income, 2) if (tot_income is not None and unified_exp is not None and net_income is not None) else None
            cash_diff = round(((cf_beg or 0.0) + (cf_net or 0.0)) - cf_end, 2) if (cf_beg is not None and cf_net is not None and cf_end is not None) else None

            lgu_records.append({
                "fiscal_year": fy,
                "lgu_type": tier,
                "reported_region_code": ref["reported_region"],
                "canonical_region_code": ref["canonical_region"],
                "province_name": ref["province_name"],
                "raw_lgu_name": ref["raw_name"],
                "canonical_name": ref["canonical_name"],
                "accounting_standard": "NGAS",
                "reported_unit": "thousand_pesos",
                "scale_factor": 1000,
                "revenue_includes_transfers": 0,
                "has_submitted_fs": has_fs,
                "assets_php": tot_assets,
                "liabilities_php": unified_liab,
                "equity_php": tot_equity,
                "revenue_php": tot_income,
                "expenses_php": unified_exp,
                "net_financial_assistance_subsidy_php": sub_net,
                "net_other_non_operating_income_php": None,
                "surplus_deficit_php": net_income,
                "cash_beginning_php": cf_beg,
                "net_cash_flow_php": cf_net,
                "cash_ending_php": cf_end,
                "equity_check_diff_php": eq_diff,
                "surplus_check_diff_php": sur_diff,
                "cash_check_diff_php": cash_diff,
                "source_file": Path(member).name,
                "source_page": ref["page"],
                # Line items
                "cash_php": cash_bs,
                "receivables_php": recv,
                "inventories_php": inv,
                "total_current_assets_php": tot_curr_a,
                "investments_php": invest,
                "ppe_php": ppe,
                "other_assets_php": other_a,
                "current_liabilities_php": curr_l,
                "long_term_liabilities_php": lt_l,
                "total_liabilities_excl_deferred_php": tot_liab_excl_def,
                "deferred_credits_php": def_cred,
                "ira_php": ira,
                "property_tax_php": prop_tax,
                "other_local_taxes_php": other_taxes,
                "service_business_income_php": svc_bus_inc,
                "personal_services_php": ps,
                "mooe_php": mooe,
                "financial_expenses_php": fin_exp,
                "subsidies_from_php": sub_from,
                "subsidies_to_php": sub_to,
                "cash_operating_net_php": cf_op_net,
                "cash_investing_net_php": cf_inv_net,
                "cash_financing_net_php": cf_fin_net,
            })

        # Store Grand Totals for reconciliation
        gt_assets = bs_l_gt[0]["vals"][-1] * 1000.0 if bs_l_gt and bs_l_gt[0]["vals"][-1] is not None else None
        gt_liab = None
        gt_eq = None
        if bs_r_gt:
            v_l = bs_r_gt[0]["vals"][3 if fy == 2002 else 2]
            v_d = bs_r_gt[0]["vals"][4 if fy == 2002 else 3]
            v_e = bs_r_gt[0]["vals"][-2]
            gt_liab = round(((v_l or 0.0) + (v_d or 0.0)) * 1000.0, 2)
            gt_eq = round(v_e * 1000.0, 2) if v_e is not None else None
        gt_rev = ie_l_gt[0]["vals"][-1] * 1000.0 if ie_l_gt and ie_l_gt[0]["vals"][-1] is not None else None
        gt_net = ie_r_gt[0]["vals"][-1] * 1000.0 if ie_r_gt and ie_r_gt[0]["vals"][-1] is not None else None

        gt_records.append({
            "fiscal_year": fy,
            "table_type": tier,
            "total_level": "grand_total",
            "region_code": None,
            "province_name": "",
            "assets_php": round(gt_assets, 2) if gt_assets is not None else None,
            "liabilities_php": gt_liab,
            "equity_php": gt_eq,
            "revenue_php": round(gt_rev, 2) if gt_rev is not None else None,
            "surplus_deficit_php": round(gt_net, 2) if gt_net is not None else None,
            "source_file": Path(member).name,
            "source_page": bs_l_gt[0]["page"] if bs_l_gt else 1,
        })

    return lgu_records, gt_records, stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse 2002-2007 Aggregate Statements into SQLite DB")
    parser.add_argument("--zip", default="COA_LGU_AFR_2002-2025.zip")
    parser.add_argument("--db", default="data/lgu_financials.sqlite")
    parser.add_argument("--out", default="data/audit_2002_2007.json")
    args = parser.parse_args()

    zip_path = Path(args.zip)
    db_path = Path(args.db)
    inventory = p3.load_inventory(zip_path)

    conn = sqlite3.connect(db_path)
    lgu_cache: Dict[Tuple[str, str, str], int] = {
        (r[1], r[2], r[3]): r[0]
        for r in conn.execute("SELECT lgu_id, lgu_type, province_name, canonical_name FROM lgus")
    }

    # Clear existing 2002-2007 rows to keep script idempotent
    conn.execute("DELETE FROM lgu_historical_line_items WHERE fiscal_year BETWEEN 2002 AND 2007")
    conn.execute("DELETE FROM lgu_financial_profiles WHERE fiscal_year BETWEEN 2002 AND 2007")
    conn.execute("DELETE FROM regional_summary_totals WHERE fiscal_year BETWEEN 2002 AND 2007")
    conn.execute("DELETE FROM source_reports WHERE fiscal_year BETWEEN 2002 AND 2007")

    all_stats = {}
    reconciliation = []
    collisions = []

    for fy in range(2002, 2008):
        member = f"COA_LGU_AFR/{fy}_Volume_III-B.pdf"
        print(f"[{fy}] Parsing {member}...", flush=True)
        recs, gts, stats = extract_year_2002_2007(zip_path, fy)
        all_stats[fy] = stats
        print(f"       {stats}", flush=True)

        inv_row = inventory.get(member, {})
        conn.execute(
            """
            INSERT OR REPLACE INTO source_reports
            (fiscal_year, filename, sha256, total_pages, accounting_standard, reported_unit, scale_factor, notes)
            VALUES (?, ?, ?, ?, 'NGAS', 'thousand_pesos', 1000, 'Aggregate BS, I&E, and Cash Flows')
            """,
            (fy, Path(member).name, inv_row.get("sha256"), int(inv_row["pages"]) if inv_row.get("pages") else None),
        )

        for r in recs:
            lgu_id = p3.get_or_create_lgu(
                conn, lgu_cache, r["lgu_type"], r["province_name"], r["canonical_name"], r["canonical_region_code"]
            )
            conn.execute(
                "INSERT OR IGNORE INTO lgu_aliases (raw_name, raw_province, lgu_type, lgu_id) VALUES (?, ?, ?, ?)",
                (r["raw_lgu_name"], r["province_name"], r["lgu_type"], lgu_id),
            )
            try:
                conn.execute(
                    """
                    INSERT INTO lgu_financial_profiles (
                        fiscal_year, lgu_id, lgu_type, reported_region_code, canonical_region_code,
                        province_name, raw_lgu_name, accounting_standard, reported_unit, scale_factor,
                        revenue_includes_transfers, has_submitted_fs,
                        assets_php, liabilities_php, equity_php, revenue_php, expenses_php,
                        net_financial_assistance_subsidy_php, net_other_non_operating_income_php,
                        surplus_deficit_php, cash_beginning_php, net_cash_flow_php, cash_ending_php,
                        equity_check_diff_php, surplus_check_diff_php, cash_check_diff_php,
                        source_file, source_page
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        r["fiscal_year"], lgu_id, r["lgu_type"], r["reported_region_code"],
                        r["canonical_region_code"], r["province_name"], r["raw_lgu_name"],
                        r["accounting_standard"], r["reported_unit"], r["scale_factor"],
                        r["revenue_includes_transfers"], r["has_submitted_fs"],
                        r["assets_php"], r["liabilities_php"], r["equity_php"],
                        r["revenue_php"], r["expenses_php"],
                        r["net_financial_assistance_subsidy_php"],
                        r["net_other_non_operating_income_php"],
                        r["surplus_deficit_php"], r["cash_beginning_php"],
                        r["net_cash_flow_php"], r["cash_ending_php"],
                        r["equity_check_diff_php"], r["surplus_check_diff_php"],
                        r["cash_check_diff_php"], r["source_file"], r["source_page"],
                    ),
                )
                conn.execute(
                    """
                    INSERT INTO lgu_historical_line_items (
                        fiscal_year, lgu_id, cash_php, receivables_php, inventories_php,
                        total_current_assets_php, investments_php, ppe_php, other_assets_php,
                        current_liabilities_php, long_term_liabilities_php,
                        total_liabilities_excl_deferred_php, deferred_credits_php,
                        ira_php, property_tax_php, other_local_taxes_php, service_business_income_php,
                        personal_services_php, mooe_php, financial_expenses_php,
                        subsidies_from_php, subsidies_to_php,
                        cash_operating_net_php, cash_investing_net_php, cash_financing_net_php,
                        source_file, source_page
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        r["fiscal_year"], lgu_id, r["cash_php"], r["receivables_php"], r["inventories_php"],
                        r["total_current_assets_php"], r["investments_php"], r["ppe_php"], r["other_assets_php"],
                        r["current_liabilities_php"], r["long_term_liabilities_php"],
                        r["total_liabilities_excl_deferred_php"], r["deferred_credits_php"],
                        r["ira_php"], r["property_tax_php"], r["other_local_taxes_php"], r["service_business_income_php"],
                        r["personal_services_php"], r["mooe_php"], r["financial_expenses_php"],
                        r["subsidies_from_php"], r["subsidies_to_php"],
                        r["cash_operating_net_php"], r["cash_investing_net_php"], r["cash_financing_net_php"],
                        r["source_file"], r["source_page"],
                    ),
                )
            except sqlite3.IntegrityError as exc:
                collisions.append({
                    "fiscal_year": fy, "tier": r["lgu_type"], "province": r["province_name"],
                    "name": r["canonical_name"], "raw": r["raw_lgu_name"], "err": str(exc),
                })

        for g in gts:
            conn.execute(
                """
                INSERT INTO regional_summary_totals (
                    fiscal_year, table_type, total_level, region_code, province_name,
                    assets_php, liabilities_php, equity_php, revenue_php, surplus_deficit_php,
                    source_file, source_page
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    g["fiscal_year"], g["table_type"], g["total_level"], g["region_code"], g["province_name"],
                    g["assets_php"], g["liabilities_php"], g["equity_php"], g["revenue_php"], g["surplus_deficit_php"],
                    g["source_file"], g["source_page"],
                ),
            )
            p_assets = conn.execute(
                "SELECT COALESCE(SUM(assets_php), 0) FROM lgu_financial_profiles WHERE fiscal_year=? AND lgu_type=?",
                (fy, g["table_type"]),
            ).fetchone()[0]
            gt_a = g["assets_php"]
            diff_pct = round(100.0 * (p_assets - gt_a) / gt_a, 4) if gt_a else None
            reconciliation.append({
                "fiscal_year": fy,
                "table_type": g["table_type"],
                "coa_grand_total_assets_php": gt_a,
                "parsed_sum_assets_php": p_assets,
                "diff_pct": diff_pct,
            })

    conn.commit()
    conn.close()

    report = {
        "stats_by_year": all_stats,
        "collisions_count": len(collisions),
        "collisions_sample": collisions[:25],
        "reconciliation": reconciliation,
    }
    Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("\n2002-2007 Reconciliation:")
    for r in reconciliation:
        print(f"  {r['fiscal_year']} {r['table_type']:12s}: coa={r['coa_grand_total_assets_php'] or 0:>16,.0f} parsed={r['parsed_sum_assets_php']:>16,.0f} diff_pct={r['diff_pct']}")
    print(f"Collisions={len(collisions)}")


if __name__ == "__main__":
    main()

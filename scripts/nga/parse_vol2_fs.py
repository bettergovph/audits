"""Parse CY 2025 Volume II Department/Office Financial Statements (SFP, SFPerf, SCF, SCBAA)."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from .common import (
    NUMERIC_TOKEN_RE,
    EntityRegistry,
    Word,
    canonical_dept_name,
    group_words_to_rows,
    join_words,
    normalize_key,
    parse_amount,
    pdftotext_bbox_pages,
)

# Page ranges in 2025_NGA_Volume_II.pdf (1-indexed PDF pages)
SFP_RANGE = (46, 165)
SFPERF_RANGE = (185, 244)
SCF_RANGE = (280, 319)
SCBAA_RANGE = (321, 339)

SECTION_HEADINGS = {
    "ASSETS",
    "CURRENT ASSETS",
    "NON-CURRENT ASSETS",
    "LIABILITIES",
    "CURRENT LIABILITIES",
    "NON-CURRENT LIABILITIES",
    "NET ASSETS/EQUITY",
    "REVENUE",
    "CURRENT OPERATING EXPENSES",
    "CASH FLOWS FROM OPERATING ACTIVITIES",
    "CASH FLOWS FROM INVESTING ACTIVITIES",
    "CASH FLOWS FROM FINANCING ACTIVITIES",
    "CASH INFLOWS",
    "CASH OUTFLOWS",
    "RECEIPTS",
    "PAYMENTS",
}


def _cluster_x_columns(numeric_words: list[Word], x_tol: float = 22.0) -> list[float]:
    """Cluster numeric tokens by their right-edge x2 to find column centers."""
    if not numeric_words:
        return []
    edges = sorted(w.x2 for w in numeric_words)
    clusters: list[list[float]] = [[edges[0]]]
    for e in edges[1:]:
        if e - clusters[-1][-1] <= x_tol:
            clusters[-1].append(e)
        else:
            clusters.append([e])
    return [sum(c) / len(c) for c in clusters]


def _extract_dept_headers(header_rows: list[list[Word]], col_right_edges: list[float], min_hdr_x: float = 200.0) -> list[str]:
    """Assign multi-line department column header words to each numeric column."""
    if not col_right_edges:
        return []
    # Column centers sit ~15pt left of right edges (numbers are right-aligned; headers centered)
    col_centers = [x2 - 18.0 for x2 in col_right_edges]
    col_lines: list[list[str]] = [[] for _ in col_right_edges]
    first_col_min_x2 = col_right_edges[0] - 58.0

    for row in header_rows:
        # Group words within this row into horizontal chunks (gap > 4.5pt splits columns cleanly)
        chunks: list[list[Word]] = [[row[0]]]
        for w in row[1:]:
            if w.x1 - chunks[-1][-1].x2 > 4.5:
                chunks.append([w])
            else:
                chunks[-1].append(w)
        for ch in chunks:
            ch_txt = join_words(ch)
            low_ch = ch_txt.lower()
            if ch[-1].x2 < first_col_min_x2 or low_ch.startswith(("particular", "account title", "accounts")):
                continue
            cx = (ch[0].x1 + ch[-1].x2) / 2.0
            best_idx = min(range(len(col_centers)), key=lambda i: abs(col_centers[i] - cx))
            col_lines[best_idx].append(ch_txt)

    headers = []
    for lines in col_lines:
        name = " ".join(lines)
        # Rejoin hyphenated word breaks like "Vice- President" -> "Vice-President"
        name = re.sub(r"-\s+", "-", name)
        # Strip leading column numbering like "1.00 Total", "2.00 Congress of the Philippines" (CY 2014)
        name = re.sub(r"^\d+\.0+\s+", "", name)
        name = re.sub(r"\s+", " ", name).strip()
        headers.append(name)
    return headers


def _parse_multicol_statement(
    pdf_path: Path,
    page_start: int,
    page_end: int,
    stmt_type: str,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    min_col_x: float = 265.0,
) -> dict:
    """Parse multi-block wide Department/Office statements (SFP, SFPerf, SCF)."""
    pages = pdftotext_bbox_pages(pdf_path, page_start, page_end)
    line_orders: dict[str, int] = {}
    summary_values: dict[str, dict[str, float]] = {}
    inserted = 0

    for offset, (_, _, words) in enumerate(pages):
        pdf_page = page_start + offset
        rows = group_words_to_rows(words, y_tol=3.0)
        if not rows:
            continue

        # Find "(in thousand pesos)" (or million pesos) line to separate title from column headers
        unit_idx = None
        unit_mult = 1000.0
        for idx, r in enumerate(rows):
            txt = join_words(r).lower()
            if "(in thousand" in txt:
                unit_idx = idx
                unit_mult = 1000.0
                break
            if "(in million" in txt:
                unit_idx = idx
                unit_mult = 1_000_000.0
                break
            if "(in pesos)" in txt:
                unit_idx = idx
                unit_mult = 1.0
                break
        if unit_idx is None:
            continue

        # Find body start (first row after unit_idx that starts on the left x1 < 220 and is NOT header label like Particulars / Account Title)
        body_start = None
        for idx in range(unit_idx + 1, len(rows)):
            if rows[idx][0].x1 < 220.0:
                left_t = join_words([w for w in rows[idx] if w.x1 < min_col_x]).strip().lower()
                if left_t.startswith(("particular", "account title", "accounts")):
                    continue
                body_start = idx
                break
        if body_start is None:
            continue

        header_rows = rows[unit_idx + 1 : body_start]
        body_rows = rows[body_start:]

        # Remove trailing footer/page-number/legend rows
        clean_body: list[list[Word]] = []
        for r in body_rows:
            txt = join_words(r)
            if re.match(r"^\d{1,3}$", txt) and r[0].y1 > 770:
                continue
            if txt.startswith("Difference between") or txt.startswith("Legend:") or txt.startswith("a - amount"):
                break
            clean_body.append(r)

        # Find numeric column right-edges from all numeric tokens in clean_body
        # Use right-edge x2 >= max(240, min_col_x) so wide 15-digit numbers in Col 0 aren't clipped by left-edge x1
        def _is_val_tok(w: Word) -> bool:
            return bool(NUMERIC_TOKEN_RE.match(w.text) or w.text in ("-", "a"))

        seed_x2_min = max(255.0, min_col_x)
        num_words = [
            w
            for r in clean_body
            for w in r
            if w.x2 >= seed_x2_min and _is_val_tok(w)
        ]
        col_edges = _cluster_x_columns(num_words, x_tol=24.0)
        if not col_edges:
            continue

        dept_headers = _extract_dept_headers(header_rows, col_edges)
        # Fallback if any header is empty
        dept_headers = [h if h else f"Unknown_{i}" for i, h in enumerate(dept_headers)]

        current_section = ""
        pending_label_parts: list[str] = []
        val_min_x2 = col_edges[0] - 28.0

        for r in clean_body:
            val_words = [w for w in r if w.x2 >= val_min_x2 and _is_val_tok(w) and any(abs(ce - w.x2) <= 28.0 for ce in col_edges)]
            val_ids = {id(w) for w in val_words}
            label_words = [w for w in r if id(w) not in val_ids and w.x2 < col_edges[0] - 25.0]
            label_txt = join_words(label_words)

            # Filter out stray footnote lines
            if not label_txt and not val_words:
                continue

            if not val_words:
                # Section heading or wrapped line-item start
                upper = label_txt.upper()
                if upper in SECTION_HEADINGS:
                    current_section = label_txt
                    pending_label_parts = []
                else:
                    pending_label_parts.append(label_txt)
                continue

            full_label = " ".join(pending_label_parts + ([label_txt] if label_txt else [])).strip()
            full_label = re.sub(r"\s+", " ", full_label)
            pending_label_parts = []
            if not full_label:
                continue

            # Map numeric words to columns
            col_vals: list[float | None] = [None] * len(col_edges)
            for w in val_words:
                if not (NUMERIC_TOKEN_RE.match(w.text) or w.text in ("-", "a")):
                    continue
                best_idx = min(range(len(col_edges)), key=lambda i: abs(col_edges[i] - w.x2))
                if abs(col_edges[best_idx] - w.x2) <= 28.0:
                    col_vals[best_idx] = parse_amount(w.text, unit_mult)

            is_total = 1 if (
                full_label.startswith("Total ")
                or full_label.startswith("TOTAL ")
                or full_label.startswith("NET ASSETS")
                or full_label.startswith("NET INCOME")
                or full_label.startswith("EXCESS OF INCOME")
                or full_label.startswith("Net Cash")
                or full_label.startswith("Surplus")
                or full_label.startswith("Cash and Cash Equivalents, Ending")
                or full_label.startswith("Cash and Cash Equivalents, End")
                or full_label.startswith("Cash Balance, Ending")
                or full_label.startswith("Net Value-")
            ) else 0

            for col_idx, raw_dept in enumerate(dept_headers):
                val = col_vals[col_idx]
                if raw_dept.upper() in ("TOTAL", "GRAND TOTAL"):
                    dept_id = None
                    canon_key = "TOTAL"
                else:
                    dept_id = registry.get_or_create_department(raw_dept)
                    canon_key = canonical_dept_name(raw_dept)

                order = line_orders.get(canon_key, 0) + 1
                line_orders[canon_key] = order

                conn.execute(
                    """INSERT INTO nga_dept_fs_lines
                       (fiscal_year, statement_type, department_id, raw_dept_name, line_order, section, line_item, is_total, amount_php, source_page)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        fiscal_year,
                        stmt_type,
                        dept_id,
                        raw_dept,
                        order,
                        current_section,
                        full_label,
                        is_total,
                        val,
                        pdf_page,
                    ),
                )
                inserted += 1

                if val is not None:
                    summary_values.setdefault(canon_key, {})[full_label] = val

    return {"lines_inserted": inserted, "summary_values": summary_values}


def _parse_scbaa(
    pdf_path: Path,
    page_start: int,
    page_end: int,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
) -> int:
    """Parse Part V Statement of Comparison of Budget and Actual Amounts (stacked 1-2 per page)."""
    pages = pdftotext_bbox_pages(pdf_path, page_start, page_end)
    inserted = 0

    for offset, (_, _, words) in enumerate(pages):
        pdf_page = page_start + offset
        rows = group_words_to_rows(words, y_tol=3.0)
        if not rows:
            continue

        # Locate each "Budgeted Amount" sub-table header row
        sub_starts = [
            idx
            for idx, r in enumerate(rows)
            if "Budgeted" in join_words(r) and "Actual" in join_words(r) and "Difference" in join_words(r)
        ]
        if not sub_starts:
            continue

        for s_idx, b_idx in enumerate(sub_starts):
            if b_idx == 0:
                continue
            # Department name is the row(s) right above "Budgeted Amount" (below previous block or below "(in thousand pesos)")
            prev_limit = 0
            if s_idx == 0:
                for i in range(b_idx - 1, -1, -1):
                    if "(in thousand pesos)" in join_words(rows[i]).lower():
                        prev_limit = i + 1
                        break
            else:
                # Find where previous sub-table ended ("Total Payments" or "Difference between")
                for i in range(b_idx - 1, sub_starts[s_idx - 1], -1):
                    t = join_words(rows[i])
                    if t.startswith("Difference between") or t.startswith("Total Payments"):
                        prev_limit = i + 1
                        break

            dept_name = " ".join(join_words(rows[i]) for i in range(prev_limit, b_idx)).strip()
            dept_name = re.sub(r"\s+", " ", dept_name)
            if not dept_name:
                continue

            if dept_name.lower() == "grand total":
                dept_id = None
            else:
                dept_id = registry.get_or_create_department(dept_name)

            # Data rows run from after "Original Final Comparable Basis..." up to next sub-table or footer
            data_start = b_idx + 2
            data_end = sub_starts[s_idx + 1] - 2 if s_idx + 1 < len(sub_starts) else len(rows)

            # Collect numeric x2 column edges across data rows
            sub_rows = rows[data_start:data_end]
            num_words = [
                w
                for r in sub_rows
                for w in r
                if w.x1 >= 240.0 and (NUMERIC_TOKEN_RE.match(w.text) or w.text in ("-", "a"))
            ]
            col_edges = _cluster_x_columns(num_words, x_tol=28.0)
            if len(col_edges) < 4:
                continue
            col_edges = col_edges[:4]

            section = "RECEIPTS"
            order = 0
            for r in sub_rows:
                txt = join_words(r)
                if not txt or txt.startswith("Difference between") or re.match(r"^\d{1,3}$", txt):
                    if txt.startswith("Difference between"):
                        break
                    continue
                if txt in ("RECEIPTS", "PAYMENTS"):
                    section = txt
                    continue
                label_words = [w for w in r if w.x1 < 245.0]
                val_words = [w for w in r if w.x1 >= 245.0]
                label_txt = join_words(label_words)
                if not label_txt or not val_words:
                    continue

                vals: list[float | None] = [None, None, None, None]
                for w in val_words:
                    if not (NUMERIC_TOKEN_RE.match(w.text) or w.text in ("-", "a")):
                        continue
                    idx = min(range(4), key=lambda i: abs(col_edges[i] - w.x2))
                    if abs(col_edges[idx] - w.x2) <= 32.0:
                        vals[idx] = parse_amount(w.text, 1000.0)

                order += 1
                is_total = 1 if label_txt.startswith("Total ") else 0
                conn.execute(
                    """INSERT INTO nga_dept_fs_lines
                       (fiscal_year, statement_type, department_id, raw_dept_name, line_order, section, line_item, is_total,
                        budget_original_php, budget_final_php, actual_php, diff_php, source_page)
                       VALUES (?, 'scbaa', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        fiscal_year,
                        dept_id,
                        dept_name,
                        order,
                        section,
                        label_txt,
                        is_total,
                        vals[0],
                        vals[1],
                        vals[2],
                        vals[3],
                        pdf_page,
                    ),
                )
                inserted += 1

    return inserted


def _sum_summary_dicts(d1: dict[str, dict[str, float]], d2: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    """Sum department financial summary line items across split NG + RA books (case-insensitive)."""
    out: dict[str, dict[str, float]] = {}
    for src in (d1, d2):
        for dept_key, items in src.items():
            dest = out.setdefault(dept_key, {})
            for label, val in items.items():
                if val is not None:
                    nk = normalize_key(label)
                    dest[nk] = dest.get(nk, 0.0) + val
    return out


def parse_vol2_financial_statements(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    sections: dict | None = None,
) -> dict:
    """Parse SFP, SFPerf, SCF, and SCBAA (or NGAS NG/RA Balance Sheet & Income/Expense) for all Departments/Offices."""
    if sections is None:
        sections = {
            "sfp_dept": SFP_RANGE,
            "sfperf_dept": SFPERF_RANGE,
            "scf_dept": SCF_RANGE,
            "scbaa": SCBAA_RANGE,
        }

    # SFP / Balance Sheet (prefer combined sfp_dept; use bs_ng_dept + bs_ra_dept in NGAS 2002-2013 when SFP is absent or <=12pp)
    sfp_range = sections.get("sfp_dept")
    bs_ng_range = sections.get("bs_ng_dept")
    bs_ra_range = sections.get("bs_ra_dept")
    sfp_lines = 0
    if sfp_range and (not (bs_ng_range or bs_ra_range) or (sfp_range[1] - sfp_range[0] + 1) > 12):
        sfp_res = _parse_multicol_statement(pdf_path, *sfp_range, "sfp", fiscal_year, conn, registry)
        sfp_summary = sfp_res["summary_values"]
        sfp_lines = sfp_res["lines_inserted"]
    elif bs_ng_range or bs_ra_range:
        ng_res = _parse_multicol_statement(pdf_path, *bs_ng_range, "sfp", fiscal_year, conn, registry) if bs_ng_range else {"lines_inserted": 0, "summary_values": {}}
        ra_res = _parse_multicol_statement(pdf_path, *bs_ra_range, "sfp", fiscal_year, conn, registry) if bs_ra_range else {"lines_inserted": 0, "summary_values": {}}
        sfp_summary = _sum_summary_dicts(ng_res["summary_values"], ra_res["summary_values"])
        sfp_lines = ng_res["lines_inserted"] + ra_res["lines_inserted"]
    else:
        sfp_summary = {}

    # SFPerf / Statement of Income and Expenses
    sfperf_range = sections.get("sfperf_dept")
    ie_ng_range = sections.get("ie_ng_dept")
    ie_ra_range = sections.get("ie_ra_dept")
    sfperf_lines = 0
    if sfperf_range and (not (ie_ng_range or ie_ra_range) or (sfperf_range[1] - sfperf_range[0] + 1) > 12):
        sfperf_res = _parse_multicol_statement(pdf_path, *sfperf_range, "sfperf", fiscal_year, conn, registry)
        sfperf_summary = sfperf_res["summary_values"]
        sfperf_lines = sfperf_res["lines_inserted"]
    elif ie_ng_range or ie_ra_range:
        ng_res = _parse_multicol_statement(pdf_path, *ie_ng_range, "sfperf", fiscal_year, conn, registry) if ie_ng_range else {"lines_inserted": 0, "summary_values": {}}
        ra_res = _parse_multicol_statement(pdf_path, *ie_ra_range, "sfperf", fiscal_year, conn, registry) if ie_ra_range else {"lines_inserted": 0, "summary_values": {}}
        sfperf_summary = _sum_summary_dicts(ng_res["summary_values"], ra_res["summary_values"])
        sfperf_lines = ng_res["lines_inserted"] + ra_res["lines_inserted"]
    else:
        sfperf_summary = {}

    scf_range = sections.get("scf_dept")
    if scf_range:
        scf_res = _parse_multicol_statement(pdf_path, *scf_range, "scf", fiscal_year, conn, registry)
        scf_summary = scf_res["summary_values"]
        scf_lines = scf_res["lines_inserted"]
    else:
        scf_summary = {}
        scf_lines = 0

    scbaa_range = sections.get("scbaa")
    scbaa_count = _parse_scbaa(pdf_path, *scbaa_range, fiscal_year, conn, registry) if scbaa_range else 0

    # Populate nga_dept_financial_summary
    all_keys = set(sfp_summary) | set(sfperf_summary) | set(scf_summary)

    def _pick(d: dict[str, float], candidates: list[str]) -> float | None:
        lower_map = {normalize_key(k): v for k, v in d.items()}
        for cand in candidates:
            ck = normalize_key(cand)
            if ck in lower_map:
                return lower_map[ck]
        for cand in candidates:
            ck = normalize_key(cand)
            for k, v in lower_map.items():
                if k.startswith(ck):
                    return v
        return None

    for key in sorted(all_keys):
        if key == "TOTAL":
            continue
        dept_id = registry.get_or_create_department(key)
        p_vals = sfp_summary.get(key, {})
        pf_vals = sfperf_summary.get(key, {})
        cf_vals = scf_summary.get(key, {})

        conn.execute(
            """INSERT INTO nga_dept_financial_summary (
                   fiscal_year, department_id, raw_dept_name,
                   total_assets_php, current_assets_php, non_current_assets_php,
                   total_liabilities_php, current_liabilities_php, non_current_liabilities_php,
                   net_assets_equity_php,
                   total_revenue_php, total_operating_expenses_php, surplus_current_ops_php,
                   net_assistance_subsidy_php, surplus_deficit_php,
                   net_cash_operating_php, net_cash_investing_php, net_cash_financing_php, cash_ending_php
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fiscal_year,
                dept_id,
                key,
                _pick(p_vals, ["TOTAL ASSETS", "Total Assets", "TOTAL ASSET", "TOTAL LIABILITIES AND EQUITY"]),
                _pick(p_vals, ["Total Current Assets", "Current Assets"]),
                _pick(p_vals, ["Total Non-Current Assets", "Non-Current Assets", "Property, Plant and Equipment"]),
                _pick(p_vals, ["TOTAL LIABILITIES", "Total Liabilities"]),
                _pick(p_vals, ["Total Current Liabilities", "Current Liabilities"]),
                _pick(p_vals, ["Total Non-Current Liabilities", "Non-Current Liabilities", "Long-Term Liabilities"]),
                _pick(p_vals, ["NET ASSETS (Total Assets less Total Liabilities)", "Total Net Assets/Equity", "TOTAL GOVERNMENT EQUITY", "Total Government Equity", "Government Equity", "TOTAL EQUITY"]),
                _pick(pf_vals, ["Total Revenue", "TOTAL INCOME", "TOTAL INCOME/REVENUE", "Income/Revenue", "Total Income/Revenue"]),
                _pick(pf_vals, ["Total Current Operating Expenses", "TOTAL EXPENSES", "Total Expenses"]),
                _pick(pf_vals, ["Surplus (Deficit) from Current Operations", "Income from Operations", "Surplus/(Deficit) from Current Operations"]),
                _pick(pf_vals, ["Net Financial Assistance/Subsidy", "Total Subsidies", "Subsidy Income from National Government"]),
                _pick(pf_vals, ["Surplus (Deficit) for the Period", "Surplus/(Deficit) for the Period", "EXCESS OF INCOME OVER EXPENSES", "Excess of Income Over Expenses", "Net Income (Loss)", "NET INCOME/(LOSS)"]),
                _pick(cf_vals, ["Net Cash Provided by (Used in) Operating Activities"]),
                _pick(cf_vals, ["Net Cash Provided by (Used in) Investing Activities"]),
                _pick(cf_vals, ["Net Cash Provided by (Used in) Financing Activities"]),
                _pick(cf_vals, ["Cash and Cash Equivalents, Ending", "Cash and Cash Equivalents, December 31", "Cash and Cash Equivalents, End of Year", "Cash Balance, Ending", "Cash, Ending"]),
            ),
        )

    conn.commit()

    # Build reconciliation check vs published TOTAL column
    tot_sfp = sfp_summary.get("TOTAL", {})
    tot_sfperf = sfperf_summary.get("TOTAL", {})
    tot_scf = scf_summary.get("TOTAL", {})
    dept_sums = conn.execute(
        """SELECT
               COUNT(*),
               SUM(total_assets_php),
               SUM(total_liabilities_php),
               SUM(net_assets_equity_php),
               SUM(total_revenue_php),
               SUM(total_operating_expenses_php),
               SUM(surplus_deficit_php),
               SUM(cash_ending_php)
           FROM nga_dept_financial_summary
           WHERE fiscal_year = ?""",
        (fiscal_year,),
    ).fetchone()

    pub_assets = _pick(tot_sfp, ["TOTAL ASSETS", "Total Assets", "TOTAL ASSET", "TOTAL LIABILITIES AND EQUITY"])
    pub_liab = _pick(tot_sfp, ["TOTAL LIABILITIES", "Total Liabilities"])
    pub_net = _pick(tot_sfp, ["NET ASSETS (Total Assets less Total Liabilities)", "Total Net Assets/Equity", "TOTAL GOVERNMENT EQUITY", "Total Government Equity", "Government Equity"])
    pub_rev = _pick(tot_sfperf, ["Total Revenue", "TOTAL INCOME", "TOTAL INCOME/REVENUE", "Income/Revenue"])
    pub_exp = _pick(tot_sfperf, ["Total Current Operating Expenses", "TOTAL EXPENSES", "Total Expenses"])
    pub_surplus = _pick(tot_sfperf, ["Surplus (Deficit) for the Period", "Surplus/(Deficit) for the Period", "EXCESS OF INCOME OVER EXPENSES", "Net Income (Loss)"])
    pub_cash_end = _pick(tot_scf, ["Cash and Cash Equivalents, Ending", "Cash and Cash Equivalents, December 31", "Cash and Cash Equivalents, End of Year", "Cash Balance, Ending"])

    def _pct(calc: float | None, pub: float | None) -> float | None:
        if calc is None or pub is None or pub == 0:
            return None
        return round((calc - pub) / abs(pub) * 100.0, 6)

    return {
        "sfp_lines": sfp_lines,
        "sfperf_lines": sfperf_lines,
        "scf_lines": scf_lines,
        "scbaa_lines": scbaa_count,
        "departments_summarized": dept_sums[0] or 0,
        "reconciliation": {
            "total_assets_php": {"sum_depts": dept_sums[1], "published_total": pub_assets, "diff_pct": _pct(dept_sums[1], pub_assets)},
            "total_liabilities_php": {"sum_depts": dept_sums[2], "published_total": pub_liab, "diff_pct": _pct(dept_sums[2], pub_liab)},
            "net_assets_equity_php": {"sum_depts": dept_sums[3], "published_total": pub_net, "diff_pct": _pct(dept_sums[3], pub_net)},
            "total_revenue_php": {"sum_depts": dept_sums[4], "published_total": pub_rev, "diff_pct": _pct(dept_sums[4], pub_rev)},
            "total_operating_expenses_php": {"sum_depts": dept_sums[5], "published_total": pub_exp, "diff_pct": _pct(dept_sums[5], pub_exp)},
            "surplus_deficit_php": {"sum_depts": dept_sums[6], "published_total": pub_surplus, "diff_pct": _pct(dept_sums[6], pub_surplus)},
            "cash_ending_php": {"sum_depts": dept_sums[7], "published_total": pub_cash_end, "diff_pct": _pct(dept_sums[7], pub_cash_end)},
        },
    }

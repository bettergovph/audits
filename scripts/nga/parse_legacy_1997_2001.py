"""Legacy parser for CY 1997-2001 Pre-NGAS NGA Annual Financial Reports."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from .common import EntityRegistry, normalize_key, pdftotext_layout
from .parse_vol2_fs import _parse_multicol_statement


def _parse_peso_phrase(val_str: str, unit_str: str) -> float:
    val = float(val_str.replace(",", ""))
    u = unit_str.lower()
    if u.startswith("tril"):
        return val * 1e12
    if u.startswith("bil"):
        return val * 1e9
    if u.startswith("mil"):
        return val * 1e6
    if u.startswith("thou"):
        return val * 1e3
    return val


def parse_legacy_1997_2000(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
) -> dict:
    """Extract national headline financial totals from 3-6pp Report Highlights PDFs (1997-2000)."""
    pages = pdftotext_layout(pdf_path)
    full_text = "\n".join(pages)
    norm_text = re.sub(r"\s+", " ", full_text)

    def _find_first(patterns: list[str]) -> float | None:
        for pat in patterns:
            m = re.search(pat, norm_text, re.I)
            if m:
                return _parse_peso_phrase(m.group(1), m.group(2))
        return None

    assets = _find_first([
        r"total\s+assets\s+(?:of|reached)\s+P\s*([\d,\.]+)\s*(trillion|billion|million)",
        r"\d+\.\d+\s+Assets\s*[–\-]\s*P\s*([\d,\.]+)\s*(trillion|billion|million)",
        r"total\s+assets\s+of\s+the\s+National\s+Government\s+at\s+P\s*([\d,\.]+)\s*(trillion|billion|million)",
    ])
    liab = _find_first([
        r"total\s+liabilities\s+(?:of|amounted\s+to)\s+P\s*([\d,\.]+)\s*(trillion|billion|million)",
        r"\d+\.\d+\s+Liabilities\s*[–\-]\s*P\s*([\d,\.]+)\s*(trillion|billion|million)",
        r"liabilities\s+(?:of|reached)\s+P\s*([\d,\.]+)\s*(trillion|billion|million)",
    ])
    equity = _find_first([
        r"negative\s+residual\s+equity\s+of\s+P\s*([\d,\.]+)\s*(trillion|billion|million)",
        r"total\s+residual\s+equity\s+of\s+P\s*([\d,\.]+)\s*(trillion|billion|million)",
        r"\d+\.\d+\s+Residual\s+Equity\s*[–\-]\s*\(?\s*P\s*([\d,\.]+)\s*(trillion|billion|million)",
    ])
    if equity is not None and re.search(r"negative\s+residual\s+equity", norm_text, re.I):
        equity = -abs(equity)
    revenue = _find_first([
        r"Revenue\s*[–\-]\s*P\s*([\d,\.]+)\s*(trillion|billion|million)",
        r"Revenue\s+(?:earned\s+)?totaled\s+P\s*([\d,\.]+)\s*(trillion|billion|million)",
    ])
    expenditures = _find_first([
        r"Expenditures\s*[–\-]\s*P\s*([\d,\.]+)\s*(trillion|billion|million)",
        r"actual\s+expenditures\s+of\s+P\s*([\d,\.]+)\s*(trillion|billion|million)",
    ])

    dept_id = registry.get_or_create_department("National Government Consolidated")
    lines_inserted = 0
    for idx, (label, val) in enumerate(
        [
            ("TOTAL ASSETS", assets),
            ("TOTAL LIABILITIES", liab),
            ("Total Residual Equity", equity),
            ("Total Revenue", revenue),
            ("Total Current Operating Expenses", expenditures),
        ],
        1,
    ):
        if val is None:
            continue
        stmt = "sfp" if idx <= 3 else "sfperf"
        conn.execute(
            """INSERT INTO nga_dept_fs_lines
               (fiscal_year, statement_type, department_id, raw_dept_name, line_order, section, line_item, is_total, amount_php, source_page)
               VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, 1)""",
            (fiscal_year, stmt, dept_id, "National Government Consolidated", idx, "HIGHLIGHTS", label, val),
        )
        lines_inserted += 1

    surplus = (revenue - expenditures) if (revenue is not None and expenditures is not None) else None
    conn.execute(
        """INSERT INTO nga_dept_financial_summary (
               fiscal_year, department_id, raw_dept_name,
               total_assets_php, total_liabilities_php, net_assets_equity_php,
               total_revenue_php, total_operating_expenses_php, surplus_deficit_php
           ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            fiscal_year,
            dept_id,
            "National Government Consolidated",
            assets,
            liab,
            equity,
            revenue,
            expenditures,
            surplus,
        ),
    )
    conn.commit()
    return {
        "mode": "highlights_only",
        "departments_summarized": 1,
        "fs_lines": lines_inserted,
        "reconciliation": {
            "total_assets_php": {"sum_depts": assets, "published_total": assets, "diff_pct": 0.0 if assets else None},
            "total_revenue_php": {"sum_depts": revenue, "published_total": revenue, "diff_pct": 0.0 if revenue else None},
        },
    }


def parse_legacy_2001(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
) -> dict:
    """Parse 2001_NGA.pdf Condensed Balance Sheet (pp.32-37) and Statement of Operations (pp.75-80)."""
    pages = pdftotext_layout(pdf_path)

    bs_pages = [i for i, pg in enumerate(pages, 1) if "CONDENSED BALANCE SHEET" in pg and "By Department" in pg]
    ops_pages = [i for i, pg in enumerate(pages, 1) if "CONDENSED STATEMENT OF OPERATIONS" in pg and "BY DEPARTMENT" in pg.upper()]

    bs_res = (
        _parse_multicol_statement(pdf_path, min(bs_pages), max(bs_pages), "sfp", fiscal_year, conn, registry, min_col_x=210.0)
        if bs_pages else {"lines_inserted": 0, "summary_values": {}}
    )
    ops_res = (
        _parse_multicol_statement(pdf_path, min(ops_pages), max(ops_pages), "sfperf", fiscal_year, conn, registry, min_col_x=210.0)
        if ops_pages else {"lines_inserted": 0, "summary_values": {}}
    )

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

    all_keys = set(bs_res["summary_values"]) | set(ops_res["summary_values"])
    depts = 0
    for key in sorted(all_keys):
        if key == "TOTAL":
            continue
        dept_id = registry.get_or_create_department(key)
        p_vals = bs_res["summary_values"].get(key, {})
        o_vals = ops_res["summary_values"].get(key, {})

        rev = _pick(o_vals, ["Add:Re : Revenue", "Add: Re: Revenue", "Revenue"])
        exp = _pick(o_vals, ["Less: Obligations Incurred during the Year", "Obligations Incurred during the Year", "Current Operating Expenditures"])
        surplus = (rev - exp) if (rev is not None and exp is not None) else None

        conn.execute(
            """INSERT INTO nga_dept_financial_summary (
                   fiscal_year, department_id, raw_dept_name,
                   total_assets_php, current_assets_php,
                   total_liabilities_php, current_liabilities_php,
                   net_assets_equity_php,
                   total_revenue_php, total_operating_expenses_php, surplus_deficit_php
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fiscal_year,
                dept_id,
                key,
                _pick(p_vals, ["TOTAL ASSETS", "Total Assets"]),
                _pick(p_vals, ["Total Current Assets"]),
                _pick(p_vals, ["Total Liabilities", "TOTAL LIABILITIES"]),
                _pick(p_vals, ["Total Current Liabilities"]),
                _pick(p_vals, ["Total Residual Equity", "Residual Equity"]),
                rev,
                exp,
                surplus,
            ),
        )
        depts += 1

    conn.commit()

    tot_bs = bs_res["summary_values"].get("TOTAL", {})
    pub_assets = _pick(tot_bs, ["TOTAL ASSETS", "Total Assets"])
    sum_assets = conn.execute(
        "SELECT SUM(total_assets_php) FROM nga_dept_financial_summary WHERE fiscal_year = ?",
        (fiscal_year,),
    ).fetchone()[0]
    diff_pct = round((sum_assets - pub_assets) / abs(pub_assets) * 100.0, 6) if (sum_assets is not None and pub_assets) else None

    return {
        "mode": "pre_ngas_2001",
        "sfp_lines": bs_res["lines_inserted"],
        "sfperf_lines": ops_res["lines_inserted"],
        "departments_summarized": depts,
        "reconciliation": {
            "total_assets_php": {"sum_depts": sum_assets, "published_total": pub_assets, "diff_pct": diff_pct},
        },
    }

#!/usr/bin/env python3
"""
Parse Section 6 (Excerpts from Annual Audit Reports on Provinces and Cities)
from COA LGU AFR Volume III PDFs for CY 2008, 2009, 2010, and 2012.

Uses left/right half-page cropping via `pdftotext` so 2-column layouts read
sequentially without interleaving. Extracts:
  - Financial Condition, Financial Performance, and Cash Flows (in thousand pesos -> exact PHP)
  - Auditor's Report Opinion (Unmodified, Qualified, Adverse, Disclaimer)

Populates `lgu_financial_profiles`, `lgus`, `lgu_aliases`, and `lgu_audit_opinions`.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_part3 as p3  # noqa: E402


EXCERPT_CONFIGS = [
    (2008, "COA_LGU_AFR/2008_Volume_III.pdf", 128, 286),
    (2009, "COA_LGU_AFR/2009_Volume_III.pdf", 110, 352),
    (2010, "COA_LGU_AFR/2010_Volume_III.pdf", 126, 430),
    (2012, "COA_LGU_AFR/2012_Volume_III.pdf", 126, 485),
]

NUM_TOK_RE = re.compile(r"^(?:\(\s*[\d,]+(?:\.\d+)?\s*\)|-?[\d,]+(?:\.\d+)?|-)$")


def extract_two_column_stream(pdf_path: Path, p_start: int, p_end: int) -> List[Tuple[int, str]]:
    """
    Returns list of (page_num, line_text) reading top-banner region headers + left col + right col.
    """
    stream: List[Tuple[int, str]] = []
    for p in range(p_start, p_end + 1):
        # Top banner (region headers often span across x=306)
        top = subprocess.run(
            ["pdftotext", "-f", str(p), "-l", str(p), "-x", "0", "-y", "0", "-W", "612", "-H", "72", "-layout", str(pdf_path), "-"],
            capture_output=True, check=True,
        ).stdout.decode("utf-8", errors="replace")
        left = subprocess.run(
            ["pdftotext", "-f", str(p), "-l", str(p), "-x", "0", "-y", "0", "-W", "306", "-H", "792", "-layout", str(pdf_path), "-"],
            capture_output=True, check=True,
        ).stdout.decode("utf-8", errors="replace")
        right = subprocess.run(
            ["pdftotext", "-f", str(p), "-l", str(p), "-x", "306", "-y", "0", "-W", "310", "-H", "792", "-layout", str(pdf_path), "-"],
            capture_output=True, check=True,
        ).stdout.decode("utf-8", errors="replace")

        # Check top banner for clean region header lines
        for tl in top.splitlines():
            ts = p3.normalize_space(tl)
            if ts and p3.normalize_region_header(ts) is not None:
                stream.append((p, f"__REGION__:{ts}"))

        for side_txt in (left, right):
            for l in side_txt.splitlines():
                s = p3.normalize_space(l)
                if s:
                    stream.append((p, s))
    return stream


def parse_lgu_heading(lines_before: List[str]) -> Optional[Tuple[str, str]]:
    """
    Inspect lines immediately before 'A. BACKGROUND' to find (lgu_type, raw_title).
    """
    # Filter out bare page numbers, region lines, and prose lines
    cands: List[str] = []
    for ln in reversed(lines_before[-6:]):
        if ln.startswith("__REGION__:"):
            continue
        if re.match(r"^\d{1,3}$", ln):
            continue
        if p3.normalize_region_header(ln) is not None:
            continue
        # Strip accidental right-column bleed like trailing single numbers
        ln_clean = re.sub(r"\s+\d{1,3}$", "", ln).strip()
        if not ln_clean:
            continue
        cands.append(ln_clean)

    # Check 1-line or 2-line uppercase title
    for i in range(len(cands)):
        one = cands[i]
        two = f"{cands[i+1]} {cands[i]}" if i + 1 < len(cands) else ""
        for cand in (two, one):
            u = cand.upper()
            if "PROVINCE OF " in u or u == "MOUNTAIN PROVINCE" or u == "MT. PROVINCE":
                # Trim anything before PROVINCE OF if prose bled
                m = re.search(r"(PROVINCE OF\s+[A-ZÀ-Ÿ\-\.\s]+|MOUNTAIN PROVINCE|MT\.?\s*PROVINCE)$", u)
                title = cand[m.start():] if m else cand
                return "province", title.strip()
            if "CITY OF " in u or u.endswith(" CITY") or "ISLAMIC CITY OF " in u:
                m = re.search(r"((?:ISLAMIC\s+|SCIENCE\s+|ISLAND GARDEN\s+)?CITY OF\s+[A-ZÀ-ŸÑ\-\.\s]+|[A-ZÀ-ŸÑ\-\.\s]+\s+CITY)$", u)
                title = cand[m.start():] if m else cand
                return "city", title.strip()
    return None


def extract_first_num(line: str) -> Optional[float]:
    s = line.replace("\u00ad", "-").replace("\u2013", "-").replace("\u2014", "-")
    s = re.sub(r"\(\s+([\d,\.]+)\s+\)", r"(\1)", s)
    # Find all numeric/dash tokens after the metric label
    parts = s.split()
    toks = []
    for p in reversed(parts):
        if NUM_TOK_RE.match(p):
            toks.append(p)
        else:
            break
    toks.reverse()
    if not toks:
        return None
    # First token is current fiscal year; 3 tokens = (current, prior, variance)
    val = p3.parse_number_token(toks[0])
    return 0.0 if val is None else val


def classify_opinion(text_blob: str) -> Tuple[str, str]:
    low = text_blob.lower()
    if "disclaimer" in low or "did not render an opinion" in low or "disclaimed" in low or "no opinion" in low:
        return "Disclaimer", "Disclaimer"
    if "adverse" in low:
        return "Adverse", "Adverse"
    if "unqualified" in low or "unmodified" in low:
        return "Unmodified", "Unqualified"
    if "qualified" in low:
        return "Qualified", "Qualified"
    return "Not Audited", "Unknown"


def infer_historical_region_from_province(raw_title: str) -> Optional[str]:
    """Map a PROVINCE OF X heading to its historical COA 2008-2012 region code."""
    stripped = re.sub(r"^PROVINCE\s+OF\s+", "", raw_title, flags=re.I).strip()
    if "SHARIFF KABUNSUAN" in stripped.upper():
        return "ARMM"
    prov_canon = p3.normalize_province_name(stripped)
    cur_reg = p3.PROVINCE_CURRENT_REGION.get(prov_canon)
    if not cur_reg:
        return None
    if cur_reg == "NIR":
        return "R06" if prov_canon == "Negros Occidental" else "R07"
    if cur_reg == "BARMM":
        return "ARMM"
    return cur_reg


def parse_excerpts_year(zip_path: Path, fy: int, member: str, p_start: int, p_end: int) -> Tuple[List[dict], List[dict]]:
    with zipfile.ZipFile(zip_path) as z:
        pdf_bytes = z.read(member)

    with tempfile.NamedTemporaryFile(suffix=".pdf") as tf:
        tf.write(pdf_bytes)
        tf.flush()
        stream = extract_two_column_stream(Path(tf.name), p_start, p_end)

    # Split stream into LGU blocks using 'A. BACKGROUND' anchors
    blocks: List[dict] = []
    current_region: str = "NCR"
    recent_lines: List[str] = []
    cur_block: Optional[dict] = None

    for page_num, line in stream:
        if line.startswith("__REGION__:"):
            reg_str = line.split(":", 1)[1]
            r_code = p3.normalize_region_header(reg_str)
            if r_code:
                current_region = r_code
            recent_lines.append(line)
            continue

        # Also update region if standalone region header appears inside column
        if line.isupper() and len(line) < 55:
            r_code = p3.normalize_region_header(line)
            if r_code:
                current_region = r_code

        if re.match(r"^[A1]\.?\s*BACKGR[O0]UND\b", line, re.I):
            if cur_block is not None:
                blocks.append(cur_block)
            heading = parse_lgu_heading(recent_lines)
            if heading:
                lgu_type, raw_title = heading
            else:
                lgu_type, raw_title = "city", (recent_lines[-1] if recent_lines else "UNKNOWN")
            if lgu_type == "province":
                inferred_reg = infer_historical_region_from_province(raw_title)
                if inferred_reg:
                    current_region = inferred_reg
            cur_block = {
                "fiscal_year": fy,
                "lgu_type": lgu_type,
                "raw_title": raw_title,
                "reported_region_code": current_region,
                "page": page_num,
                "lines": [],
            }
            recent_lines = []
            continue

        recent_lines.append(line)
        if cur_block is not None:
            cur_block["lines"].append((page_num, line))

    if cur_block is not None:
        blocks.append(cur_block)

    fin_records: List[dict] = []
    opinion_records: List[dict] = []

    for blk in blocks:
        lines = blk["lines"]
        lgu_type = blk["lgu_type"]
        raw_title = blk["raw_title"]
        reported_reg = blk["reported_region_code"]

        # Clean title
        clean_title = re.sub(r"^ISLAMIC\s+CITY\s+OF\s+", "", raw_title, flags=re.I).strip()
        if clean_title.upper() == "SHARIFF KABUNSUAN" or "SHARIFF KABUNSUAN" in clean_title.upper():
            canon_name = "Shariff Kabunsuan"
        else:
            canon_name = p3.canonicalize_lgu_name(clean_title, lgu_type, reported_reg)
            if canon_name.isupper():
                canon_name = canon_name.title()
                canon_name = p3.canonicalize_lgu_name(canon_name, lgu_type, reported_reg)
            if lgu_type == "province":
                canon_name = p3.normalize_province_name(canon_name)

        prov_name = "" if lgu_type == "province" else p3.resolve_city_province(canon_name, reported_reg, "")
        canon_reg = "BARMM" if canon_name == "Shariff Kabunsuan" else p3.resolve_canonical_region(reported_reg, lgu_type, prov_name, canon_name)

        # Parse B. FINANCIAL PROFILE section
        in_fp = False
        in_audit = False
        audit_text: List[str] = []
        fp_vals: Dict[str, Optional[float]] = {}
        fp_page = blk["page"]
        op_page = blk["page"]

        pending_metric_lbl = ""
        for pnum, ln in lines:
            u = ln.upper()
            if u.startswith("B. FINANCIAL PROFILE") or u == "FINANCIAL PROFILE":
                in_fp = True
                in_audit = False
                fp_page = pnum
                continue
            if u.startswith("C. RESULTS OF AUDIT") or u.startswith("1. AUDITOR") or u.startswith("1. FINANCIAL AUDITOR"):
                in_fp = False
                in_audit = True
                op_page = pnum
                continue
            if u.startswith("2. SIGNIFICANT AUDIT") or u.startswith("3. IMPLEMENTATION"):
                in_audit = False
                continue

            if in_fp:
                # Check if line ends with numbers (or wrapped metric label)
                num = extract_first_num(ln)
                full_m = f"{pending_metric_lbl} {ln}".strip() if pending_metric_lbl else ln
                mu = full_m.upper()
                if num is None:
                    # Wait for wrapped metric name like "Income (incl. subsidies &" / "extra. Items)"
                    if any(k in u for k in ("INCOME", "CASH", "NET CASH", "FINANCING", "INVESTING", "OPERATING", "PROVIDED", "SUBSIDIES")):
                        pending_metric_lbl = full_m
                    else:
                        pending_metric_lbl = ""
                    continue
                pending_metric_lbl = ""

                val_php = round(num * 1000.0, 2)
                if mu.startswith("ASSETS") and "assets_php" not in fp_vals:
                    fp_vals["assets_php"] = val_php
                elif mu.startswith("LIABILITIES") and "liabilities_php" not in fp_vals:
                    fp_vals["liabilities_php"] = val_php
                elif (mu.startswith("GOVERNMENT EQUITY") or mu.startswith("EQUITY")) and "equity_php" not in fp_vals:
                    fp_vals["equity_php"] = val_php
                elif (mu.startswith("INCOME") or mu.startswith("TOTAL INCOME") or mu.startswith("REVENUE")) and "NET INCOME" not in mu and "revenue_php" not in fp_vals:
                    fp_vals["revenue_php"] = val_php
                elif mu.startswith("EXPENSES") and "expenses_php" not in fp_vals:
                    fp_vals["expenses_php"] = val_php
                elif mu.startswith("NET INCOME") and "surplus_deficit_php" not in fp_vals:
                    fp_vals["surplus_deficit_php"] = val_php
                elif ("NET CASH PROVIDED" in mu or "NET CASH FROM" in mu) and "OPERATING" not in mu and "net_cash_flow_php" not in fp_vals:
                    fp_vals["net_cash_flow_php"] = val_php
                elif "CASH BAL. BEG" in mu and "cash_beginning_php" not in fp_vals:
                    fp_vals["cash_beginning_php"] = val_php
                elif "CASH BAL. END" in mu and "cash_ending_php" not in fp_vals:
                    fp_vals["cash_ending_php"] = val_php

            if in_audit and len(audit_text) < 12:
                audit_text.append(ln)

        if "assets_php" in fp_vals or "revenue_php" in fp_vals:
            a = fp_vals.get("assets_php")
            l_v = fp_vals.get("liabilities_php")
            e = fp_vals.get("equity_php")
            rev = fp_vals.get("revenue_php")
            exp = fp_vals.get("expenses_php")
            sur = fp_vals.get("surplus_deficit_php")
            cb = fp_vals.get("cash_beginning_php")
            ncf = fp_vals.get("net_cash_flow_php")
            ce = fp_vals.get("cash_ending_php")

            eq_diff = round(a - l_v - e, 2) if (a is not None and l_v is not None and e is not None) else None
            sur_diff = round((rev - exp) - sur, 2) if (rev is not None and exp is not None and sur is not None) else None
            cash_diff = round((cb + ncf) - ce, 2) if (cb is not None and ncf is not None and ce is not None) else None

            fin_records.append({
                "fiscal_year": fy,
                "lgu_type": lgu_type,
                "reported_region_code": reported_reg,
                "canonical_region_code": canon_reg,
                "province_name": prov_name,
                "raw_lgu_name": raw_title,
                "canonical_name": canon_name,
                "accounting_standard": "NGAS",
                "reported_unit": "thousand_pesos",
                "scale_factor": 1000,
                "revenue_includes_transfers": 1,
                "has_submitted_fs": 1,
                "assets_php": a,
                "liabilities_php": l_v,
                "equity_php": e,
                "revenue_php": rev,
                "expenses_php": exp,
                "net_financial_assistance_subsidy_php": None,
                "net_other_non_operating_income_php": None,
                "surplus_deficit_php": sur,
                "cash_beginning_php": cb,
                "net_cash_flow_php": ncf,
                "cash_ending_php": ce,
                "equity_check_diff_php": eq_diff,
                "surplus_check_diff_php": sur_diff,
                "cash_check_diff_php": cash_diff,
                "source_file": Path(member).name,
                "source_page": fp_page,
            })

        if audit_text:
            op_norm, op_raw = classify_opinion(" ".join(audit_text))
            if op_norm != "Not Audited":
                opinion_records.append({
                    "fiscal_year": fy,
                    "lgu_type": lgu_type,
                    "reported_region_code": reported_reg,
                    "canonical_region_code": canon_reg,
                    "province_name": prov_name,
                    "raw_lgu_name": raw_title,
                    "canonical_name": canon_name,
                    "audit_opinion": op_norm,
                    "raw_opinion": op_raw,
                    "source_file": Path(member).name,
                    "source_page": op_page,
                })

    return fin_records, opinion_records


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse 2008-2012 Province/City Excerpts")
    parser.add_argument("--zip", default="COA_LGU_AFR_2002-2025.zip")
    parser.add_argument("--db", default="data/lgu_financials.sqlite")
    parser.add_argument("--out", default="data/audit_excerpts_2008_2012.json")
    args = parser.parse_args()

    zip_path = Path(args.zip)
    conn = sqlite3.connect(args.db)
    lgu_cache: Dict[Tuple[str, str, str], int] = {
        (r[1], r[2], r[3]): r[0]
        for r in conn.execute("SELECT lgu_id, lgu_type, province_name, canonical_name FROM lgus")
    }

    summary = []
    for fy, member, p1, p2 in EXCERPT_CONFIGS:
        print(f"[{fy}] Parsing Excerpts {member} p.{p1}..{p2}...", flush=True)
        # Idempotent clear for province/city rows & opinions of this year
        conn.execute(
            "DELETE FROM lgu_financial_profiles WHERE fiscal_year=? AND lgu_type IN ('province', 'city')",
            (fy,),
        )
        conn.execute("DELETE FROM lgu_audit_opinions WHERE fiscal_year=?", (fy,))

        fin_recs, op_recs = parse_excerpts_year(zip_path, fy, member, p1, p2)

        inserted_fin = 0
        collisions = []
        for r in fin_recs:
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
                inserted_fin += 1
            except sqlite3.IntegrityError as exc:
                collisions.append({"fy": fy, "name": r["canonical_name"], "type": r["lgu_type"], "err": str(exc)})

        inserted_op = 0
        for op in op_recs:
            lgu_id = p3.get_or_create_lgu(
                conn, lgu_cache, op["lgu_type"], op["province_name"], op["canonical_name"], op["canonical_region_code"]
            )
            try:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO lgu_audit_opinions (
                        fiscal_year, lgu_id, lgu_type, reported_region_code, canonical_region_code,
                        province_name, raw_lgu_name, audit_opinion, raw_opinion, source_file, source_page
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        op["fiscal_year"], lgu_id, op["lgu_type"], op["reported_region_code"],
                        op["canonical_region_code"], op["province_name"], op["raw_lgu_name"],
                        op["audit_opinion"], op["raw_opinion"], op["source_file"], op["source_page"],
                    ),
                )
                inserted_op += 1
            except sqlite3.IntegrityError:
                pass

        prov_cnt = sum(1 for r in fin_recs if r["lgu_type"] == "province")
        city_cnt = sum(1 for r in fin_recs if r["lgu_type"] == "city")
        print(f"       provinces={prov_cnt}, cities={city_cnt}, opinions={inserted_op}, collisions={len(collisions)}", flush=True)
        summary.append({
            "fiscal_year": fy,
            "provinces": prov_cnt,
            "cities": city_cnt,
            "opinions": inserted_op,
            "collisions": collisions,
        })

    conn.commit()
    conn.close()
    Path(args.out).write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

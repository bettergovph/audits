"""Dynamic TOC-free section and schedule boundary detector for COA NGA AFR PDFs (2002-2025)."""

from __future__ import annotations

import re
from pathlib import Path

from .common import pdftotext_layout


def _has_total_row(pg: str) -> bool:
    for l in [ln for ln in pg.splitlines() if ln.strip()][:35]:
        s = l.strip()
        if re.match(r"^(GRAND\s+TOTAL|TOTAL)\b", s, re.I) and re.search(r"[\d,\(\)\-]+", s):
            return True
    return False


def _split_blocks(pages: list[str], start_pg: int, end_pg: int) -> list[tuple[int, int, str]]:
    """Split a contiguous schedule range (1-indexed) into column blocks using TOTAL row restarts."""
    if start_pg > end_pg:
        return []
    starts = [start_pg]
    for p in range(start_pg + 1, end_pg + 1):
        if _has_total_row(pages[p - 1]):
            starts.append(p)
    blocks = []
    for idx, s in enumerate(starts):
        e = starts[idx + 1] - 1 if idx + 1 < len(starts) else end_pg
        hdr = "\n".join([ln for ln in pages[s - 1].splitlines() if ln.strip()][:18])
        blocks.append((s, e, hdr))
    return blocks


def _infer_saaodb_cols(hdr_text: str) -> list[str]:
    """Infer column field names for one block of Consolidated SAAODB/SAAOB using column x positions."""
    raw_lines = [l for l in hdr_text.splitlines() if l.strip()]
    # Stop strictly before any data row ("GRAND TOTAL ...", "TOTAL ...")
    hdr_lines: list[str] = []
    for l in raw_lines:
        s = l.strip()
        if re.match(r"^(GRAND\s+TOTAL|TOTAL)\b", s, re.I) and re.search(r"\d", s):
            break
        hdr_lines.append(l)

    if not hdr_lines:
        return []

    # Find sub-column header line (contains PS, MOOE, CO, etc.)
    sub_idx = None
    for idx in range(len(hdr_lines) - 1, -1, -1):
        if len(re.findall(r"\b(PS|MOOE|FINEX|FE|CO|TOTAL)\b", hdr_lines[idx], re.I)) >= 3:
            sub_idx = idx
            break
    if sub_idx is None:
        return []

    def _norm_tok(t: str) -> str:
        u = t.upper()
        return "finex" if u in ("FE", "FINEX") else u.lower()

    cols: list[tuple[float, str, bool]] = []
    for m in re.finditer(r"\b(PS|MOOE|FINEX|FE|CO|TOTAL)\b", hdr_lines[sub_idx], re.I):
        cx = (m.start() + m.end()) / 2.0
        cols.append((cx, _norm_tok(m.group(1)), False))

    # Also capture standalone TOTAL headers on the line(s) right above sub_idx (e.g., Total Allotments/Obligations/Disb)
    for prev_i in (sub_idx - 1, sub_idx - 2):
        if prev_i < 0:
            continue
        for m in re.finditer(r"\bTOTAL\b", hdr_lines[prev_i], re.I):
            cx = (m.start() + m.end()) / 2.0
            if all(abs(cx - existing_x) > 8.0 for existing_x, _, _ in cols):
                cols.append((cx, "total", True))

    cols.sort(key=lambda c: c[0])
    group_lines = hdr_lines[max(0, sub_idx - 4) : sub_idx]

    # Parse spans (chunks separated by >=2 spaces) on each group_line
    # Macro groups on upper lines: Appropriations, Allotments, Unreleased Appropriations, Obligations, Unobligated Allotments, Disbursements, Unpaid Obligations
    def _spans_at_line(line: str) -> list[tuple[int, int, str]]:
        return [(m.start(), m.end(), m.group(0).strip().lower()) for m in re.finditer(r"\S+(?: \S+)*", line)]

    line_spans = [_spans_at_line(gl) for gl in group_lines]

    def _context_at(x: float) -> str:
        parts: list[str] = []
        for spans in line_spans:
            # Find span covering x, or spanning close to x
            hit = None
            for sx, ex, txt in spans:
                if sx - 10 <= x <= ex + 10:
                    hit = txt
                    break
            if hit:
                parts.append(hit)
        return " | ".join(parts)

    # Group columns into contiguous sub-blocks (ending at each 'total' or right before next 'ps')
    # so the first columns (e.g. PS) inherit the header spanning over the middle columns of the group.
    sub_groups: list[list[int]] = []
    cur: list[int] = []
    for idx, (cx, tok, is_standalone) in enumerate(cols):
        if is_standalone:
            if cur:
                sub_groups.append(cur)
                cur = []
            sub_groups.append([idx])
            continue
        if tok == "ps" and cur:
            sub_groups.append(cur)
            cur = [idx]
            continue
        cur.append(idx)
        if tok == "total":
            sub_groups.append(cur)
            cur = []
    if cur:
        sub_groups.append(cur)

    low_all = re.sub(r"\s+", " ", " ".join(group_lines).lower())
    has_not_covered_disb = "not covered" in low_all and "disbursements" in low_all
    has_oblig_macro = "obligations" in low_all and "unpaid" not in low_all
    has_disb_macro = "disbursements" in low_all

    out_map: dict[int, str] = {}
    cur_group = ""
    for idxs in sub_groups:
        if len(idxs) == 1 and cols[idxs[0]][2]:
            # Standalone total
            if cur_group == "allot_ovd":
                out_map[idxs[0]] = "allotments_total"
            elif cur_group == "oblig_ovd":
                out_map[idxs[0]] = "obligations_total"
            elif cur_group == "disb_ovd":
                out_map[idxs[0]] = "disbursements_total"
            else:
                out_map[idxs[0]] = f"{cur_group}_total"
            continue

        mid_x = (cols[idxs[0]][0] + cols[idxs[-1]][0]) / 2.0
        ctx_parts = [_context_at(mid_x)] + [_context_at(cols[k][0]) for k in idxs]
        ctx = " | ".join(p for p in ctx_parts if p)

        grp = cur_group
        if "unpaid" in ctx:
            grp = "unpaid"
        elif "unobligated" in ctx:
            grp = "unoblig"
        elif "unreleased" in ctx:
            grp = "unreleased"
        elif "overdraft" in ctx:
            grp = "allot_ovd"
        elif "not covered" in ctx:
            if "disbursements" in ctx or cur_group.startswith("disb") or (has_disb_macro and not has_oblig_macro):
                grp = "disb_ovd"
            else:
                grp = "oblig_ovd"
        elif "covered by" in ctx:
            if "disbursements" in ctx or cur_group.startswith("disb") or (has_disb_macro and "unobligated" in low_all):
                grp = "disb_cov"
            else:
                grp = "oblig_cov"
        elif "disbursements" in ctx:
            grp = "disb_cov" if has_not_covered_disb else "disb"
        elif "allotments" in ctx:
            grp = "allotments"
        elif "appropriations" in ctx:
            grp = "appropriations"
        elif "obligations" in ctx:
            grp = "oblig_cov"

        cur_group = grp or cur_group or "col"
        for k in idxs:
            tok = cols[k][1]
            if cur_group == "unreleased" and tok == "total":
                out_map[k] = "unreleased_appropriations_total"
            elif cur_group == "oblig_cov" and tok == "total":
                out_map[k] = "obligations_covered_total"
            elif cur_group == "oblig_ovd" and tok == "total":
                out_map[k] = "obligations_overdraft_total"
            elif cur_group == "unoblig" and tok == "total":
                out_map[k] = "unobligated_allotments_total"
            elif cur_group == "unpaid" and tok == "total":
                out_map[k] = "unpaid_obligations_total"
            elif cur_group == "disb" and tok == "total":
                out_map[k] = "disbursements_total"
            elif cur_group == "disb" and tok != "total":
                out_map[k] = f"disb_cov_{tok}"
            elif cur_group == "disb_cov" and tok == "total":
                out_map[k] = "disb_cov_total" if has_not_covered_disb else "disbursements_total"
            elif cur_group == "allot_ovd" and tok == "total":
                out_map[k] = "allot_ovd_total"
            else:
                out_map[k] = f"{cur_group}_{tok}"

    return [out_map[i] for i in range(len(cols))]


def _infer_schedule_cols(sched_key: str, hdr_text: str, block_idx: int) -> list[str]:
    """Map column header text of a Part VIII schedule block to canonical DB fields."""
    low = re.sub(r"\s+", " ", hdr_text.lower())
    if sched_key == "disallowances":
        return ["disallowances_charges"]
    if sched_key == "cash":
        if "cash on hand" in low or ("total" in low and "local currency" in low):
            return ["cash_total", "cash_on_hand", "cash_bank_local"]
        if "foreign currency" in low or "cash equivalents" in low:
            return ["cash_bank_foreign", "cash_treasury", "cash_equivalents"]
    if sched_key == "receivables":
        if "loans and receivable" in low or "lease receivable" in low:
            return ["receivables_net_total", "receivables_loans", "receivables_lease"]
        if "inter-agency" in low or "other receivables" in low:
            return ["receivables_inter_agency", "receivables_intra_agency", "receivables_other"]
    if sched_key == "advances":
        if "operating expenses" in low or "payroll" in low:
            return ["advances_total", "advances_operating", "advances_payroll"]
        if "disbursing officer" in low or "officers and employees" in low:
            return ["advances_sdo", "advances_officers"]
    if sched_key == "ppe":
        if "land improvements" in low or ("total" in low and "land" in low and "infrastructure" not in low):
            return ["ppe_total", "ppe_land", "ppe_land_imp"]
        if "infrastructure" in low or "buildings" in low:
            return ["ppe_infra", "ppe_buildings", "ppe_machinery"]
        if "transportation" in low or "furniture" in low:
            return ["ppe_transport", "ppe_furniture", "ppe_leased"]
        if "heritage" in low or "service concession" in low:
            return ["ppe_leased_imp", "ppe_heritage", "ppe_service_concession"]
        if "construction in progress" in low or "bearer" in low:
            return ["ppe_bearer", "ppe_cip", "ppe_other"]
    if sched_key == "fin_liabilities":
        if "total" in low and "payables" in low and "tax refunds" not in low:
            return ["financial_liabilities_total", "payables"]
        if "bills/bonds" in low or "tax refunds" in low or "loans payable" in low:
            return ["bills_bonds_loans", "tax_refunds_payable"]
    if sched_key == "trust_liabilities":
        if "total" in low and "disaster" in low:
            return ["trust_liabilities_total", "trust_base", "trust_drrmf"]
        if "bail bonds" in low or "guaranty" in low:
            return ["trust_bail_bonds", "trust_guaranty"]
        if "customers" in low or "disallowances" in low:
            return ["trust_customers", "trust_disallowances"]
    if sched_key == "revenue":
        if "tax revenue" in low or "service income" in low:
            return ["revenue_total", "revenue_tax", "revenue_service"]
        if "business income" in low or "shares, grants" in low:
            return ["revenue_business", "revenue_grants", "revenue_gains"]
    if sched_key == "expenses":
        if "personnel" in low and "maintenance" in low:
            return ["expenses_total", "expenses_ps", "expenses_mooe"]
        if "total" in low and "personnel" in low and "maintenance" not in low:
            return ["expenses_total", "expenses_ps"]
        if "maintenance" in low and "financial" in low and "non-cash" not in low:
            return ["expenses_mooe", "expenses_finex"]
        if "direct" in low and "non-cash" in low and "financial" not in low:
            return ["expenses_direct", "expenses_non_cash"]
        if "financial" in low or "non-cash" in low:
            return ["expenses_finex", "expenses_direct", "expenses_non_cash"]

    if block_idx == 0:
        total_map = {
            "cash": "cash_total",
            "receivables": "receivables_net_total",
            "advances": "advances_total",
            "ppe": "ppe_total",
            "fin_liabilities": "financial_liabilities_total",
            "trust_liabilities": "trust_liabilities_total",
            "revenue": "revenue_total",
            "expenses": "expenses_total",
        }
        return [total_map.get(sched_key, f"{sched_key}_total")]
    return []


def detect_vol2_sections(pdf_path: Path, year: int) -> dict:
    """Detect all Department FS, SAAODB, and Schedule page ranges in Vol. II / Vol. I-B."""
    pages = pdftotext_layout(pdf_path)
    n_pages = len(pages)

    # Find end of Table of Contents
    toc_end = 0
    for i in range(1, min(20, n_pages + 1)):
        up = pages[i - 1].upper()
        if "TABLE OF CONTENTS" in up or ("PART" in up and "PAGE" in up and "STATEMENT" in up):
            toc_end = i

    # Detect start of trailing restated prior-year Part IX (only in 2016-2025 Vol II)
    restated_start = n_pages + 1
    seen_main_sfp = False
    for i in range(toc_end + 1, n_pages + 1):
        top = "\n".join(pages[i - 1].splitlines()[:14])
        low = top.lower()
        if "statement of financial position" in low:
            if not seen_main_sfp and i < n_pages * 0.4:
                seen_main_sfp = True
            elif i > n_pages * 0.65 and (
                f"cy {year - 1}" in low
                or f"fy {year - 1}" in low
                or f"{year - 1} detailed" in low
                or ("restated" in low and str(year) not in low)
            ):
                restated_start = i
                break

    pages_by_key: dict[str, list[int]] = {}

    def _add(key: str, p: int) -> None:
        pages_by_key.setdefault(key, []).append(p)

    for i in range(toc_end + 1, min(restated_start, n_pages + 1)):
        lines = [l.strip() for l in pages[i - 1].splitlines() if l.strip()][:16]
        top_short = " ".join(lines[:8])
        top_full = " ".join(lines[:14])
        hdr_band = " ".join(lines[4:14]).lower()
        low_s = top_short.lower()
        low_f = top_full.lower()

        is_elim = "eliminat" in low_s
        is_inc = (
            ("increase" in low_f and "(decrease)" in low_f)
            or "with increase" in low_s
            or ("(restated)" in low_f and "total" not in hdr_band)
            or (bool(re.search(rf"\b{year}\b", hdr_band)) and bool(re.search(rf"\b{year - 1}\b", hdr_band)))
        )
        is_prior_only = f"december 31, {year - 1}" in low_s and str(year) not in low_s

        # 1. Schedules
        if "schedule of overdraft in allotments" in low_s:
            _add("overdraft", i)
            continue
        if "schedule of commitment fees" in low_s:
            _add("commitment_fees", i)
            continue
        if "by account" in low_s and "by agency" not in low_s:
            continue
        if ("schedule of receivables - disallowances" in low_s or "disallowances/charges" in low_s) and ("by department" in low_s or "by agency" in low_s):
            _add("disallowances", i)
            continue
        if "schedule of cash and cash equivalents" in low_s and ("by department" in low_s or "by agency" in low_s):
            _add("cash", i)
            continue
        if ("schedule of net receivables" in low_s or "schedule of receivables" in low_s) and "disallowances" not in low_s and ("by department" in low_s or "by agency" in low_s):
            _add("receivables", i)
            continue
        if "schedule of advances" in low_s and ("by department" in low_s or "by agency" in low_s):
            _add("advances", i)
            continue
        if "schedule of property, plant and equipment" in low_s and ("by department" in low_s or "by agency" in low_s):
            _add("ppe", i)
            continue
        if "schedule of financial liabilities" in low_s and ("by department" in low_s or "by agency" in low_s):
            _add("fin_liabilities", i)
            continue
        if "schedule of trust liabilities" in low_s and ("by department" in low_s or "by agency" in low_s):
            _add("trust_liabilities", i)
            continue
        if "schedule of revenue" in low_s and ("by department" in low_s or "by agency" in low_s):
            _add("revenue", i)
            continue
        if ("schedule of current operating expenses" in low_s or "schedule of operating expenses" in low_s) and ("by department" in low_s or "by agency" in low_s):
            _add("expenses", i)
            continue

        # 2. Consolidated SAAODB / SAAOB By Department/Agency & Allotment Class
        if (
            "appropriations" in low_s
            and "allotments" in low_s
            and ("by agency" in low_s or "allotment class" in low_s)
            and "foreign-assisted" not in low_s
            and "overdraft" not in low_s
            and ("department/agencies" in low_f or "by department/office/by agency" in low_s or "by department/by agency" in low_s)
        ):
            _add("saaodb_ag", i)
            continue

        if is_elim or is_inc or is_prior_only:
            continue

        # 3. Department-level Financial Statements
        has_dept_cols = "by department" in low_f or (
            year >= 2014
            and bool(
                re.search(
                    r"\b(total|congress|office|department|commission|executive|university|college|supreme|judiciary|ombudsman|senate|house|authority|council|bangsamoro|constitutional|autonomous|metropolitan)\b",
                    hdr_band,
                )
            )
        )
        is_ng = "ng books" in low_f or "national government books" in low_f
        is_ra = "ra books" in low_f or "regular agency books" in low_f
        if has_dept_cols:
            if "detailed statement of financial position" in low_f or ("balance sheet" in low_f and "schedule" not in low_f):
                if is_ng and not is_ra:
                    _add("bs_ng_dept", i)
                elif is_ra and not is_ng:
                    _add("bs_ra_dept", i)
                elif not is_ng and not is_ra:
                    _add("sfp_dept", i)
            elif "detailed statement of financial performance" in low_f or ("statement of income and expenses" in low_f and "schedule" not in low_f):
                if is_ng and not is_ra:
                    _add("ie_ng_dept", i)
                elif is_ra and not is_ng:
                    _add("ie_ra_dept", i)
                elif not is_ng and not is_ra:
                    _add("sfperf_dept", i)
            elif "statement of cash flows" in low_s and "schedule" not in low_s:
                if not is_ng and not is_ra:
                    _add("scf_dept", i)
            elif "statement of comparison of budget and actual" in low_s:
                _add("scbaa", i)

    def _best_range(pts: list[int]) -> list[int]:
        runs: list[list[int]] = []
        for p in pts:
            if not runs or p - runs[-1][1] > 4:
                runs.append([p, p])
            else:
                runs[-1][1] = p
        return max(runs, key=lambda r: (r[1] - r[0], -r[0]))

    ranges: dict[str, list[int]] = {k: _best_range(pts) for k, pts in pages_by_key.items() if pts}

    out: dict = {
        "total_pages": n_pages,
        "toc_end": toc_end,
        "restated_start": restated_start,
    }
    for k in ("sfp_dept", "sfperf_dept", "scf_dept", "scbaa", "bs_ng_dept", "bs_ra_dept", "ie_ng_dept", "ie_ra_dept", "overdraft", "commitment_fees"):
        if k in ranges:
            out[k] = tuple(ranges[k])

    if "saaodb_ag" in ranges:
        s, e = ranges["saaodb_ag"]
        blocks = _split_blocks(pages, s, e)
        raw_blocks = [
            [f"b{idx+1}", bs, be, _infer_saaodb_cols(hdr)]
            for idx, (bs, be, hdr) in enumerate(blocks)
        ]
        # Disambiguate split-across-blocks Disbursements Not Covered (e.g. 2022 b5/b6)
        seen_disb_cov = False
        for idx, blk in enumerate(raw_blocks):
            cols_list = blk[3]
            if seen_disb_cov and "unpaid_obligations_total" in cols_list and "oblig_ovd_ps" in cols_list:
                # Rename leading oblig_ovd / obligations_total to disb_ovd / disbursements_total
                renamed = []
                for c in cols_list:
                    if c.startswith("oblig_ovd_"):
                        renamed.append(c.replace("oblig_ovd_", "disb_ovd_"))
                    elif c == "obligations_overdraft_total":
                        renamed.append("disb_ovd_total")
                    elif c == "obligations_total":
                        renamed.append("disbursements_total")
                    else:
                        renamed.append(c)
                blk[3] = renamed
                if idx > 0 and "disbursements_total" in raw_blocks[idx - 1][3]:
                    raw_blocks[idx - 1][3] = [
                        "disb_cov_total" if c == "disbursements_total" else c
                        for c in raw_blocks[idx - 1][3]
                    ]
            if any(c.startswith("disb_cov_") for c in blk[3]):
                seen_disb_cov = True
        out["saaodb_blocks"] = [tuple(b) for b in raw_blocks]

    sched_blocks = {}
    for skey in ("cash", "receivables", "disallowances", "advances", "ppe", "fin_liabilities", "trust_liabilities", "revenue", "expenses"):
        if skey in ranges:
            s, e = ranges[skey]
            blocks = _split_blocks(pages, s, e)
            parsed_blocks = []
            for idx, (bs, be, hdr) in enumerate(blocks):
                cols = _infer_schedule_cols(skey, hdr, idx)
                if cols:
                    parsed_blocks.append((bs, be, cols))
            if parsed_blocks:
                sched_blocks[skey] = parsed_blocks
    out["schedule_blocks"] = sched_blocks
    return out


def detect_vol1_sections(pdf_path: Path, year: int) -> dict:
    """Detect Part VI Opinions, Part VII Findings, Part VIII Prior-Year Recs, and Annex A in Vol. I / Vol. I-A."""
    pages = pdftotext_layout(pdf_path)
    n_pages = len(pages)

    toc_end = 5
    for i in range(1, min(25, n_pages + 1)):
        pg = pages[i - 1]
        if "TABLE OF CONTENTS" in pg.upper() or len(re.findall(r"\.{4,}\s*\d+", pg)) >= 3:
            toc_end = i

    opinions_pages: list[int] = []
    findings_pages: list[int] = []
    recs_pages: list[int] = []
    annex_pages: list[int] = []

    current_part: str | None = None
    for i in range(toc_end + 1, n_pages + 1):
        pg = pages[i - 1]
        lines = [l.strip() for l in pg.splitlines()[:14] if l.strip()]
        top = " ".join(lines)
        low = top.lower()
        up_full = pg.upper()

        is_divider = len(pg.strip()) < 350 and bool(re.search(r"\bPART\s+[IVX]+\b", up_full))

        if is_divider:
            if "SUMMARY OF AUDIT" in up_full and "OPINION" in up_full:
                current_part = "opinions"
            elif ("SIGNIFICANT" in up_full and "OBSERVATION" in up_full) or ("AUDIT RESULT" in up_full):
                current_part = "findings"
            elif "PRIOR YEAR" in up_full and "RECOMMENDATION" in up_full:
                current_part = "prior_recs"
            elif "ANNEX" in up_full:
                current_part = "annex_a"
            elif "GENDER" in up_full or "HIGHLIGHTS OF ACCOMPLISHMENT" in up_full:
                current_part = "other"
            else:
                current_part = "other"
        else:
            # Section-start triggers when no standalone Part divider page exists
            first4 = " ".join(lines[:4]).lower()
            if "summary of audit opinions" in first4 or ("audit opinion" in first4 and ("reason for modified" in low or "um q a d" in low)):
                current_part = "opinions"
            elif (
                ("significant audit observations and recommendations" in first4 or "significant and common audit observations" in first4 or ("common and significant audit observations" in first4 and len(lines) > 4))
                and "status of implementation" not in low
                and current_part != "prior_recs"
            ):
                current_part = "findings"
            elif "status of implementation of prior year" in first4 or "status of implementation of prior years" in first4:
                current_part = "prior_recs"
            elif "consolidated audit observations on gender" in first4:
                current_part = "other"
            elif ("annex a" in first4 or "list of agencies" in first4) and i > n_pages * 0.65:
                current_part = "annex_a"

        if current_part == "opinions":
            opinions_pages.append(i)
        elif current_part == "findings":
            findings_pages.append(i)
        elif current_part == "prior_recs":
            recs_pages.append(i)
        elif current_part == "annex_a":
            if annex_pages and re.search(r"\bANNEX\s+[B-Z]\b", top.upper()) and i > annex_pages[0] + 2:
                current_part = "other"
            else:
                annex_pages.append(i)

    def _best_span(lst: list[int], exclude: set[int] | None = None) -> tuple[int, int] | None:
        pts = sorted(p for p in lst if not exclude or p not in exclude)
        if not pts:
            return None
        runs: list[list[int]] = []
        for p in pts:
            if not runs or p - runs[-1][1] > 3:
                runs.append([p, p])
            else:
                runs[-1][1] = p
        best = max(runs, key=lambda r: (r[1] - r[0], -r[0]))
        return (best[0], best[1])

    op_span = _best_span(opinions_pages)
    opinions_set = set(opinions_pages)
    if op_span is not None:
        opinions_set |= set(range(op_span[0], op_span[1] + 1))
    return {
        "total_pages": n_pages,
        "toc_end": toc_end,
        "opinions": op_span,
        "findings": _best_span(findings_pages, exclude=opinions_set),
        "prior_recs": _best_span(recs_pages),
        "annex_a": _best_span(annex_pages),
    }

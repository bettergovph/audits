"""Parse CY 2025 Volume II Agency-level SAAODB, Overdrafts, Commitment Fees, and Schedules."""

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
SAAODB_BLOCKS = [
    ("b1", 424, 432, [
        "appropriations_ps", "appropriations_mooe", "appropriations_finex", "appropriations_co", "appropriations_total",
        "allotments_ps", "allotments_mooe", "allotments_finex", "allotments_co", "allotments_total",
    ]),
    ("b2", 433, 441, [
        "unreleased_ps", "unreleased_mooe", "unreleased_finex", "unreleased_co", "unreleased_appropriations_total",
        "oblig_cov_ps", "oblig_cov_mooe", "oblig_cov_finex", "oblig_cov_co", "obligations_covered_total",
    ]),
    ("b3", 442, 450, [
        "oblig_ovd_ps", "oblig_ovd_mooe", "oblig_ovd_finex", "oblig_ovd_co", "obligations_overdraft_total",
        "obligations_total",
        "unoblig_ps", "unoblig_mooe", "unoblig_finex", "unoblig_co", "unobligated_allotments_total",
    ]),
    ("b4", 451, 459, [
        "disb_cov_ps", "disb_cov_mooe", "disb_cov_finex", "disb_cov_co", "disb_cov_total",
        "disb_ovd_ps", "disb_ovd_mooe", "disb_ovd_finex", "disb_ovd_co", "disb_ovd_total",
        "disbursements_total",
    ]),
    ("b5", 460, 468, [
        "unpaid_ps", "unpaid_mooe", "unpaid_finex", "unpaid_co", "unpaid_obligations_total",
    ]),
]

SCHED_SPECS = [
    {
        "name": "Schedule 5: Cash and Cash Equivalents",
        "blocks": [
            (535, 540, ["cash_total", "cash_on_hand", "cash_bank_local"]),
            (541, 546, ["cash_bank_foreign", "cash_treasury", "cash_equivalents"]),
        ],
        "reconcile_field": "cash_total",
    },
    {
        "name": "Schedule 11: Net Receivables",
        "blocks": [
            (574, 579, ["receivables_net_total", "receivables_loans", "receivables_lease"]),
            (580, 585, ["receivables_inter_agency", "receivables_intra_agency", "receivables_other"]),
        ],
        "reconcile_field": "receivables_net_total",
    },
    {
        "name": "Schedule 12: Receivables - Disallowances/Charges",
        "blocks": [
            (586, 590, ["disallowances_charges"]),
        ],
        "reconcile_field": "disallowances_charges",
    },
    {
        "name": "Schedule 14: Advances",
        "blocks": [
            (597, 601, ["advances_total", "advances_operating", "advances_payroll"]),
            (602, 606, ["advances_sdo", "advances_officers"]),
        ],
        "reconcile_field": "advances_total",
    },
    {
        "name": "Schedule 15: PPE",
        "blocks": [
            (607, 612, ["ppe_total", "ppe_land", "ppe_land_imp"]),
            (613, 618, ["ppe_infra", "ppe_buildings", "ppe_machinery"]),
            (619, 624, ["ppe_transport", "ppe_furniture", "ppe_leased"]),
            (625, 630, ["ppe_leased_imp", "ppe_heritage", "ppe_service_concession"]),
            (631, 636, ["ppe_bearer", "ppe_cip", "ppe_other"]),
        ],
        "reconcile_field": "ppe_total",
    },
    {
        "name": "Schedule 17: Financial Liabilities",
        "blocks": [
            (641, 647, ["financial_liabilities_total", "payables"]),
            (648, 654, ["bills_bonds_loans", "tax_refunds_payable"]),
        ],
        "reconcile_field": "financial_liabilities_total",
    },
    {
        "name": "Schedule 18: Trust Liabilities",
        "blocks": [
            (655, 659, ["trust_liabilities_total", "trust_base", "trust_drrmf"]),
            (660, 664, ["trust_bail_bonds", "trust_guaranty"]),
            (665, 669, ["trust_customers", "trust_disallowances"]),
        ],
        "reconcile_field": "trust_liabilities_total",
    },
    {
        "name": "Schedule 19: Revenue",
        "blocks": [
            (670, 676, ["revenue_total", "revenue_tax", "revenue_service"]),
            (677, 683, ["revenue_business", "revenue_grants", "revenue_gains"]),
        ],
        "reconcile_field": "revenue_total",
    },
    {
        "name": "Schedule 20: Current Operating Expenses",
        "blocks": [
            (684, 690, ["expenses_total", "expenses_ps", "expenses_mooe"]),
            (691, 697, ["expenses_finex", "expenses_direct", "expenses_non_cash"]),
        ],
        "reconcile_field": "expenses_total",
    },
]


def _cluster_x_columns(numeric_words: list[Word], x_tol: float = 20.0) -> list[float]:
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


def _is_num_token(w: Word) -> bool:
    return bool(NUMERIC_TOKEN_RE.match(w.text) or w.text in ("-", "a"))


def _parse_block_rows(
    pdf_path: Path,
    page_start: int,
    page_end: int,
    col_names: list[str],
    min_num_x: float = 240.0,
    x_tol: float = 22.0,
) -> tuple[list[dict], dict[str, float]]:
    """Parse one contiguous multi-page block of a Department/Agency table."""
    pages = pdftotext_bbox_pages(pdf_path, page_start, page_end)
    records: list[dict] = []
    published_totals: dict[str, float] = {}

    # Detect baseline x1 for department vs agency across the whole block
    all_page_rows: list[tuple[int, list[list[Word]]]] = []
    dept_x_candidates: list[float] = []
    senate_x_candidates: list[float] = []
    for offset, (_, _, words) in enumerate(pages):
        pdf_page = page_start + offset
        rows = group_words_to_rows(words, y_tol=3.0)
        all_page_rows.append((pdf_page, rows))
        for r in rows:
            t = join_words(r)
            if t.startswith("Congress of") or t.startswith("Department of "):
                dept_x_candidates.append(r[0].x1)
            elif t.startswith("Senate") or t.startswith("House of Representatives"):
                senate_x_candidates.append(r[0].x1)

    base_dept_x = min(dept_x_candidates) if dept_x_candidates else 70.0
    if senate_x_candidates:
        min_sen = min(x for x in senate_x_candidates if x > base_dept_x + 1.0) if any(x > base_dept_x + 1.0 for x in senate_x_candidates) else (base_dept_x + 5.0)
        agency_x_threshold = (base_dept_x + min_sen) / 2.0
    else:
        agency_x_threshold = base_dept_x + 3.8

    cur_dept = ""
    pending_parts: list[str] = []
    pending_x1: float | None = None

    for pdf_page, rows in all_page_rows:
        # Find where body starts: below "(in thousand pesos)" (or millions) and column header rows
        unit_idx = None
        unit_mult = 1000.0
        for idx, r in enumerate(rows):
            low = join_words(r).lower()
            if "(in thousand" in low:
                unit_idx = idx
                unit_mult = 1000.0
                break
            if "(in million" in low:
                unit_idx = idx
                unit_mult = 1_000_000.0
                break
        if unit_idx is None:
            continue

        # Body starts at first row after unit_idx that contains either GRAND TOTAL/TOTAL or a left-side label + numbers (or a known dept)
        # Skip header rows where all words are column names (PS, MOOE, Total, Amount, etc.)
        data_start = None
        for idx in range(unit_idx + 1, len(rows)):
            r = rows[idx]
            txt = join_words(r)
            if r[0].x1 >= base_dept_x - 15.0 and r[0].x1 < min_num_x and (
                txt.startswith("GRAND TOTAL")
                or txt.startswith("TOTAL")
                or any(_is_num_token(w) and w.x1 >= min_num_x for w in r)
                or txt.startswith("Congress of")
                or txt.startswith("Office of")
                or txt.startswith("Department of")
            ):
                data_start = idx
                break
        if data_start is None:
            continue

        body_rows: list[list[Word]] = []
        for r in rows[data_start:]:
            txt = join_words(r)
            if not txt:
                continue
            # Ignore rotated margin page numbers (x2 well left of dept column) or bottom page numbers
            if re.match(r"^\d{1,3}$", txt) and (r[-1].x2 < base_dept_x - 15.0 or r[0].y1 > 750):
                continue
            if (
                txt.startswith("Difference between")
                or txt.startswith("Legend:")
                or txt.startswith("a - amount")
                or txt.startswith("a - Amount")
            ):
                break
            body_rows.append(r)

        num_words = [w for r in body_rows for w in r if w.x1 >= min_num_x and _is_num_token(w)]
        col_edges: list[float] = []
        for tol in (x_tol, 14.0, 11.0, 8.0, 5.0):
            cand = _cluster_x_columns(num_words, x_tol=tol)
            if len(cand) > len(col_names):
                cand = cand[-len(col_names):]
            if len(cand) == len(col_names):
                col_edges = cand
                break

        # Determine left boundary of numeric columns
        label_max_x = (col_edges[0] - 48.0) if col_edges else min_num_x

        for r in body_rows:
            label_words = [w for w in r if base_dept_x - 15.0 <= w.x1 < min(min_num_x, label_max_x)]
            val_words = [w for w in r if w.x1 >= min(min_num_x, label_max_x) and _is_num_token(w)]
            label_txt = join_words(label_words)

            # Clear stale pending_parts if a new unindented top-level Department header begins
            if label_words and label_words[0].x1 <= agency_x_threshold and pending_parts and (
                pending_x1 is None or pending_x1 > agency_x_threshold
                or label_txt.startswith(("Department of ", "Congress ", "Office of the ", "Commission on ", "National ", "The Judiciary", "Other Executive", "State Universities", "Presidential ", "Joint ", "Autonomous ", "Civil Service", "Metropolitan "))
            ):
                pending_parts = []
                pending_x1 = None

            # Wrapped-label line: either no numbers, or wide table with only stray '-' tokens in <=3 cols
            is_wrapped_label = (not val_words) or (
                len(col_names) >= 5 and len(val_words) < len(col_names) / 2 and all(w.text == "-" for w in val_words)
            )
            if label_txt and is_wrapped_label:
                if pending_x1 is None:
                    pending_x1 = label_words[0].x1
                pending_parts.append(label_txt)
                continue

            if not label_txt and not val_words:
                continue

            # If a row has numbers but no label text, it's either a continuation line's values or stray
            if not label_txt and val_words and not pending_parts:
                continue

            row_x1 = pending_x1 if pending_x1 is not None else (label_words[0].x1 if label_words else base_dept_x)
            full_label = " ".join(pending_parts + ([label_txt] if label_txt else [])).strip()
            full_label = re.sub(r"\s+", " ", full_label)
            pending_parts = []
            pending_x1 = None

            if not full_label:
                continue

            vals: dict[str, float | None] = {c: None for c in col_names}
            if len(col_edges) == len(col_names):
                for w in val_words:
                    idx = min(range(len(col_edges)), key=lambda i: abs(col_edges[i] - w.x2))
                    if abs(col_edges[idx] - w.x2) <= 32.0:
                        vals[col_names[idx]] = parse_amount(w.text, unit_mult)

            upper = full_label.upper()
            if upper in ("GRAND TOTAL", "TOTAL"):
                row_level = "grand_total"
                dept_name = "GRAND TOTAL"
                for c, v in vals.items():
                    if v is not None:
                        published_totals[c] = v
            elif row_x1 <= agency_x_threshold:
                row_level = "department"
                cur_dept = canonical_dept_name(full_label)
                dept_name = cur_dept
            else:
                row_level = "agency"
                dept_name = cur_dept

            records.append(
                {
                    "row_level": row_level,
                    "dept_name": dept_name,
                    "raw_name": full_label,
                    "vals": vals,
                    "source_page": pdf_page,
                }
            )

    return records, published_totals


def _merge_blocks(blocks_records: list[list[dict]]) -> list[dict]:
    """Merge multi-block records keyed on (row_level, dept_name, normalized_name, occurrence)."""
    merged: dict[tuple[str, str, str, int], dict] = {}
    ordered_keys: list[tuple[str, str, str, int]] = []

    for recs in blocks_records:
        seen_counts: dict[tuple[str, str, str], int] = {}
        for rec in recs:
            base_k = (rec["row_level"], rec["dept_name"], normalize_key(rec["raw_name"]))
            occ = seen_counts.get(base_k, 0) + 1
            seen_counts[base_k] = occ
            full_k = (*base_k, occ)
            if full_k not in merged:
                merged[full_k] = {
                    "row_level": rec["row_level"],
                    "dept_name": rec["dept_name"],
                    "raw_name": rec["raw_name"],
                    "vals": dict(rec["vals"]),
                    "source_page": rec["source_page"],
                }
                ordered_keys.append(full_k)
            else:
                merged[full_k]["vals"].update(rec["vals"])

    return [merged[k] for k in ordered_keys]


def _parse_saaodb(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    blocks: list | None = None,
) -> dict:
    if blocks is None:
        blocks = SAAODB_BLOCKS
    if not blocks:
        return {"rows_inserted": 0, "skipped": True, "reconciliation": {}}

    blocks_recs: list[list[dict]] = []
    pub_totals: dict[str, float] = {}
    for _, s, e, cols in blocks:
        if not cols:
            continue
        recs, pt = _parse_block_rows(pdf_path, s, e, cols, min_num_x=250.0, x_tol=18.0)
        blocks_recs.append(recs)
        pub_totals.update(pt)

    if not blocks_recs:
        return {"rows_inserted": 0, "skipped": True, "reconciliation": {}}

    merged = _merge_blocks(blocks_recs)
    inserted = 0
    for row in merged:
        lvl = row["row_level"]
        if lvl == "grand_total":
            dept_id = None
            agency_id = None
        elif lvl == "department":
            dept_id = registry.get_or_create_department(row["dept_name"])
            agency_id = None
        else:
            dept_id = registry.get_or_create_department(row["dept_name"])
            agency_id = registry.get_or_create_agency(dept_id, row["raw_name"], source="saaodb")

        v = row["vals"]
        allot = v.get("allotments_total")
        oblig = v.get("obligations_total")
        disb = v.get("disbursements_total")
        oblig_rate = round((oblig / allot) * 100.0, 2) if allot and oblig is not None else None
        disb_rate = round((disb / oblig) * 100.0, 2) if oblig and disb is not None else None

        conn.execute(
            """INSERT INTO nga_agency_saaodb (
                   fiscal_year, department_id, agency_id, row_level, raw_dept_name, raw_name,
                   appropriations_ps_php, appropriations_mooe_php, appropriations_finex_php, appropriations_co_php, appropriations_total_php,
                   allotments_ps_php, allotments_mooe_php, allotments_finex_php, allotments_co_php, allotments_total_php,
                   unreleased_appropriations_total_php, obligations_covered_total_php, obligations_overdraft_total_php,
                   obligations_total_php, unobligated_allotments_total_php, disbursements_total_php, unpaid_obligations_total_php,
                   obligation_rate_pct, disbursement_rate_pct, source_page
               ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                fiscal_year, dept_id, agency_id, lvl, row["dept_name"], row["raw_name"],
                v.get("appropriations_ps"), v.get("appropriations_mooe"), v.get("appropriations_finex"), v.get("appropriations_co"), v.get("appropriations_total"),
                v.get("allotments_ps"), v.get("allotments_mooe"), v.get("allotments_finex"), v.get("allotments_co"), allot,
                v.get("unreleased_appropriations_total"), v.get("obligations_covered_total"), v.get("obligations_overdraft_total"),
                oblig, v.get("unobligated_allotments_total"), disb, v.get("unpaid_obligations_total"),
                oblig_rate, disb_rate, row["source_page"],
            ),
        )
        inserted += 1

    # Reconcile dept sums and agency sums vs published GRAND TOTAL
    recon = {}
    for col in ["appropriations_total", "allotments_total", "obligations_total", "disbursements_total", "unpaid_obligations_total"]:
        db_col = f"{col}_php"
        d_sum = conn.execute(
            f"SELECT SUM({db_col}) FROM nga_agency_saaodb WHERE fiscal_year = ? AND row_level = 'department'",
            (fiscal_year,),
        ).fetchone()[0] or 0.0
        a_sum = conn.execute(
            f"SELECT SUM({db_col}) FROM nga_agency_saaodb WHERE fiscal_year = ? AND row_level = 'agency'",
            (fiscal_year,),
        ).fetchone()[0] or 0.0
        pub = pub_totals.get(col)
        recon[col] = {
            "published": pub,
            "sum_depts": d_sum,
            "sum_agencies": a_sum,
            "dept_diff_pct": round((d_sum - pub) / pub * 100.0, 6) if pub else None,
            "agency_diff_pct": round((a_sum - pub) / pub * 100.0, 6) if pub else None,
        }

    return {"rows_inserted": inserted, "reconciliation": recon}


SCHED_KEY_META = {
    "cash": ("Cash and Cash Equivalents", "cash_total"),
    "receivables": ("Net Receivables", "receivables_net_total"),
    "disallowances": ("Receivables - Disallowances/Charges", "disallowances_charges"),
    "advances": ("Advances", "advances_total"),
    "ppe": ("PPE", "ppe_total"),
    "fin_liabilities": ("Financial Liabilities", "financial_liabilities_total"),
    "trust_liabilities": ("Trust Liabilities", "trust_liabilities_total"),
    "revenue": ("Revenue", "revenue_total"),
    "expenses": ("Current Operating Expenses", "expenses_total"),
}


def _parse_schedules(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    sched_specs: list[dict] | None = None,
) -> dict:
    if sched_specs is None:
        sched_specs = SCHED_SPECS
    if not sched_specs:
        return {"rows_inserted": 0, "skipped": True, "reconciliation": {}}

    # Unified store keyed by (row_level, dept_name, normalized_name, occ)
    master: dict[tuple[str, str, str, int], dict] = {}
    sched_recon: dict[str, dict] = {}

    for spec in sched_specs:
        blocks_recs: list[list[dict]] = []
        pub_totals: dict[str, float] = {}
        for s, e, cols in spec["blocks"]:
            recs, pt = _parse_block_rows(pdf_path, s, e, cols, min_num_x=290.0, x_tol=22.0)
            blocks_recs.append(recs)
            pub_totals.update(pt)

        merged = _merge_blocks(blocks_recs)
        rf = spec["reconcile_field"]
        dept_sum = 0.0
        agency_sum = 0.0
        dept_cnt = 0
        agency_cnt = 0

        # Track seen within this schedule to align occurrence keys cleanly
        seen_in_sched: dict[tuple[str, str, str], int] = {}
        for row in merged:
            lvl = row["row_level"]
            dname = row["dept_name"]
            rname = row["raw_name"]
            # Handle Senate / Office of the Vice-President normalization so all schedules join onto same agency row
            if lvl == "agency" and dname == "Congress of the Philippines" and rname == "Senate":
                rname = "Senate of the Philippines"

            base_k = (lvl, dname, normalize_key(rname))
            occ = seen_in_sched.get(base_k, 0) + 1
            seen_in_sched[base_k] = occ
            full_k = (*base_k, occ)

            if full_k not in master:
                master[full_k] = {
                    "row_level": lvl,
                    "dept_name": dname,
                    "raw_name": rname,
                    "vals": {},
                }
            master[full_k]["vals"].update(row["vals"])

            val = row["vals"].get(rf)
            if val is not None:
                if lvl == "department":
                    dept_sum += val
                    dept_cnt += 1
                elif lvl == "agency":
                    agency_sum += val
                    agency_cnt += 1

        pub = pub_totals.get(rf)
        sched_recon[spec["name"]] = {
            "published": pub,
            "dept_count": dept_cnt,
            "agency_count": agency_cnt,
            "sum_depts": dept_sum,
            "sum_agencies": agency_sum,
            "dept_diff_pct": round((dept_sum - pub) / abs(pub) * 100.0, 6) if pub else None,
            "agency_diff_pct": round((agency_sum - pub) / abs(pub) * 100.0, 6) if pub else None,
        }

    # Insert all merged schedule rows
    inserted = 0
    for (_, _, _, _), row in master.items():
        lvl = row["row_level"]
        if lvl == "grand_total":
            dept_id = None
            agency_id = None
        elif lvl == "department":
            dept_id = registry.get_or_create_department(row["dept_name"])
            agency_id = None
        else:
            dept_id = registry.get_or_create_department(row["dept_name"])
            agency_id = registry.get_or_create_agency(dept_id, row["raw_name"], source="vol2_sched")

        v = row["vals"]
        conn.execute(
            """INSERT INTO nga_agency_schedules (
                   fiscal_year, department_id, agency_id, row_level, raw_dept_name, raw_name,
                   cash_total_php, cash_on_hand_php, cash_bank_local_php, cash_bank_foreign_php, cash_treasury_php, cash_equivalents_php,
                   receivables_net_total_php, receivables_loans_php, receivables_lease_php, receivables_inter_agency_php, receivables_intra_agency_php, receivables_other_php,
                   disallowances_charges_php,
                   advances_total_php, advances_operating_php, advances_payroll_php, advances_sdo_php, advances_officers_php,
                   ppe_total_php, ppe_land_php, ppe_infra_php, ppe_buildings_php, ppe_machinery_php, ppe_transport_php, ppe_cip_php,
                   financial_liabilities_total_php, payables_php, bills_bonds_loans_php, tax_refunds_payable_php,
                   trust_liabilities_total_php,
                   revenue_total_php, revenue_tax_php, revenue_service_php, revenue_business_php, revenue_grants_php, revenue_gains_php,
                   expenses_total_php, expenses_ps_php, expenses_mooe_php, expenses_finex_php, expenses_direct_php, expenses_non_cash_php
               ) VALUES (
                   ?, ?, ?, ?, ?, ?,
                   ?, ?, ?, ?, ?, ?,
                   ?, ?, ?, ?, ?, ?,
                   ?,
                   ?, ?, ?, ?, ?,
                   ?, ?, ?, ?, ?, ?, ?,
                   ?, ?, ?, ?,
                   ?,
                   ?, ?, ?, ?, ?, ?,
                   ?, ?, ?, ?, ?, ?
               )""",
            (
                fiscal_year, dept_id, agency_id, lvl, row["dept_name"], row["raw_name"],
                v.get("cash_total"), v.get("cash_on_hand"), v.get("cash_bank_local"), v.get("cash_bank_foreign"), v.get("cash_treasury"), v.get("cash_equivalents"),
                v.get("receivables_net_total"), v.get("receivables_loans"), v.get("receivables_lease"), v.get("receivables_inter_agency"), v.get("receivables_intra_agency"), v.get("receivables_other"),
                v.get("disallowances_charges"),
                v.get("advances_total"), v.get("advances_operating"), v.get("advances_payroll"), v.get("advances_sdo"), v.get("advances_officers"),
                v.get("ppe_total"), v.get("ppe_land"), v.get("ppe_infra"), v.get("ppe_buildings"), v.get("ppe_machinery"), v.get("ppe_transport"), v.get("ppe_cip"),
                v.get("financial_liabilities_total"), v.get("payables"), v.get("bills_bonds_loans"), v.get("tax_refunds_payable"),
                v.get("trust_liabilities_total"),
                v.get("revenue_total"), v.get("revenue_tax"), v.get("revenue_service"), v.get("revenue_business"), v.get("revenue_grants"), v.get("revenue_gains"),
                v.get("expenses_total"), v.get("expenses_ps"), v.get("expenses_mooe"), v.get("expenses_finex"), v.get("expenses_direct"), v.get("expenses_non_cash"),
            ),
        )
        inserted += 1

    return {"rows_inserted": inserted, "reconciliation": sched_recon}


def _parse_schedule4_overdraft(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    page_range: tuple[int, int] | None = (531, 534),
) -> dict:
    """Parse Schedule 4: Overdraft in Allotments By Dept/Agency/Act."""
    if not page_range:
        return {"rows_inserted": 0, "skipped": True, "published_total": None, "sum_rows": 0.0}
    pages = pdftotext_bbox_pages(pdf_path, *page_range)
    inserted = 0
    cur_dept = ""
    cur_agency = ""
    pub_total = None
    sum_rows = 0.0

    for offset, (_, _, words) in enumerate(pages):
        pdf_page = page_range[0] + offset
        rows = group_words_to_rows(words, y_tol=3.0)
        # Find header row with Agency, ACT, PS, MOOE, FinEx, CO, TOTAL
        hdr_idx = None
        for i, r in enumerate(rows):
            t = join_words(r)
            if "ACT" in t and "MOOE" in t and "TOTAL" in t:
                hdr_idx = i
                break
        if hdr_idx is None:
            continue

        hdr_words = rows[hdr_idx]
        act_x1 = next((w.x1 for w in hdr_words if w.text == "ACT"), 240.0) - 15.0
        ps_x1 = next((w.x1 for w in hdr_words if w.text == "PS"), 290.0) - 20.0

        body = rows[hdr_idx + 1 :]
        num_words = [w for r in body for w in r if w.x1 >= ps_x1 and _is_num_token(w)]
        col_edges = _cluster_x_columns(num_words, x_tol=22.0)
        if len(col_edges) > 5:
            col_edges = col_edges[-5:]

        pending_agency: list[str] = []
        pending_act: list[str] = []

        for r in body:
            txt = join_words(r)
            if not txt or (re.match(r"^\d{1,3}$", txt) and (r[-1].x2 < 60.0 or r[0].y1 > 550)):
                continue
            if txt.startswith("Difference") or txt.startswith("Legend"):
                break

            label_w = [w for w in r if 60.0 <= w.x1 < act_x1]
            act_w = [w for w in r if act_x1 <= w.x1 < ps_x1]
            val_w = [w for w in r if w.x1 >= ps_x1 and _is_num_token(w)]

            ltxt = join_words(label_w)
            atxt = join_words(act_w)

            if not val_w:
                if ltxt:
                    pending_agency.append(ltxt)
                if atxt:
                    pending_act.append(atxt)
                continue

            agency_str = " ".join(pending_agency + ([ltxt] if ltxt else [])).strip()
            act_str = " ".join(pending_act + ([atxt] if atxt else [])).strip()
            pending_agency = []
            pending_act = []

            vals = [None] * 5
            if len(col_edges) == 5:
                for w in val_w:
                    idx = min(range(5), key=lambda i: abs(col_edges[i] - w.x2))
                    vals[idx] = parse_amount(w.text, 1000.0)

            if agency_str.upper() in ("TOTAL", "GRAND TOTAL"):
                pub_total = vals[4]
                continue

            # Department and Agency subtotal rows have NO ACT code; only leaf rows have an ACT code
            x1_pos = label_w[0].x1 if label_w else 999.0
            if not act_str:
                if x1_pos < 80.0 and agency_str:
                    cur_dept = canonical_dept_name(agency_str)
                    cur_agency = ""
                elif agency_str:
                    cur_agency = agency_str
                continue

            if agency_str:
                cur_agency = agency_str
            eff_agency = agency_str or cur_agency
            if not eff_agency:
                continue

            dept_id = registry.get_or_create_department(cur_dept) if cur_dept else None
            agency_id = registry.resolve_agency(eff_agency, cur_dept)
            if not agency_id and dept_id:
                agency_id = registry.get_or_create_agency(dept_id, eff_agency, source="sched4")

            conn.execute(
                """INSERT INTO nga_overdraft_allotments
                   (fiscal_year, department_id, agency_id, raw_dept_name, raw_name, act_code,
                    ps_php, mooe_php, finex_php, co_php, total_php, source_page)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    fiscal_year, dept_id, agency_id, cur_dept, eff_agency, act_str or None,
                    vals[0], vals[1], vals[2], vals[3], vals[4], pdf_page,
                ),
            )
            inserted += 1
            if vals[4] is not None:
                sum_rows += vals[4]

    return {"rows_inserted": inserted, "published_total": pub_total, "sum_rows": sum_rows}


def _parse_schedule21_commitment_fees(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    page_range: tuple[int, int] | None = (698, 701),
) -> dict:
    """Parse Schedule 21: Commitment Fees Paid By Creditor/Agency/Project."""
    if not page_range:
        return {"rows_inserted": 0, "skipped": True, "published_total": None, "sum_rows": 0.0}
    pages = pdftotext_bbox_pages(pdf_path, *page_range)
    inserted = 0
    cur_section = ""
    cur_creditor = ""
    pub_total = None
    sum_rows = 0.0
    pending_ag: list[str] = []
    pending_proj: list[str] = []
    pending_loan: list[str] = []

    for offset, (_, _, words) in enumerate(pages):
        pdf_page = page_range[0] + offset
        rows = group_words_to_rows(words, y_tol=3.0)
        hdr_idx = None
        for i, r in enumerate(rows):
            t = join_words(r)
            if "Availing" in t and "Project" in t and "Loan" in t:
                hdr_idx = i
                break
        if hdr_idx is None:
            continue

        # Column boundaries: Availing Agency (< 208), Project (208..430), Loan Account (430..505), Amount (>= 505)
        for r in rows[hdr_idx + 1 :]:
            txt = join_words(r)
            if not txt or re.match(r"^\d{1,3}$", txt):
                continue
            if txt.startswith("Difference") or txt.startswith("Legend"):
                break

            ag_w = [w for w in r if w.x1 < 208.0]
            proj_w = [w for w in r if 208.0 <= w.x1 < 428.0]
            loan_w = [w for w in r if 428.0 <= w.x1 < 508.0]
            amt_w = [w for w in r if w.x1 >= 508.0 and _is_num_token(w)]

            ag_t = join_words(ag_w)
            proj_t = join_words(proj_w)
            loan_t = join_words(loan_w)

            # Section / creditor / Grand Total rows (no project and no loan)
            if amt_w and not proj_t and not loan_t and not pending_proj:
                val = parse_amount(amt_w[-1].text, 1000.0)
                if ag_t.startswith("A.") or ag_t.startswith("B."):
                    cur_section = ag_t
                elif ag_t.lower() == "grand total":
                    pub_total = val
                else:
                    cur_creditor = ag_t
                pending_ag, pending_proj, pending_loan = [], [], []
                continue

            if not amt_w:
                if ag_t:
                    pending_ag.append(ag_t)
                if proj_t:
                    pending_proj.append(proj_t)
                if loan_t:
                    pending_loan.append(loan_t)
                continue

            full_ag = " ".join(pending_ag + ([ag_t] if ag_t else [])).strip()
            full_proj = " ".join(pending_proj + ([proj_t] if proj_t else [])).strip()
            full_loan = " ".join(pending_loan + ([loan_t] if loan_t else [])).strip()
            pending_ag, pending_proj, pending_loan = [], [], []

            val = parse_amount(amt_w[-1].text, 1000.0)
            aid = registry.resolve_agency(full_ag)
            conn.execute(
                """INSERT INTO nga_commitment_fees
                   (fiscal_year, section, creditor, availing_agency, agency_id, project, loan_account, amount_php, source_page)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (fiscal_year, cur_section, cur_creditor, full_ag, aid, full_proj, full_loan, val, pdf_page),
            )
            inserted += 1
            if val is not None:
                sum_rows += val

    return {"rows_inserted": inserted, "published_total": pub_total, "sum_rows": sum_rows}


def parse_vol2_agencies_and_schedules(
    pdf_path: Path,
    fiscal_year: int,
    conn: sqlite3.Connection,
    registry: EntityRegistry,
    sections: dict | None = None,
) -> dict:
    """Parse Consolidated SAAODB, Schedules 5/11/12/14/15/17/18/19/20, Overdraft, and Commitment Fees."""
    if sections is None:
        saaodb_blocks = SAAODB_BLOCKS
        sched_specs = SCHED_SPECS
        overdraft_range = (531, 534)
        commitment_range = (698, 701)
    else:
        saaodb_blocks = sections.get("saaodb_blocks") or []
        raw_sb = sections.get("schedule_blocks") or {}
        sched_specs = []
        for skey, (label, recon_field) in SCHED_KEY_META.items():
            if skey in raw_sb and raw_sb[skey]:
                sched_specs.append({"name": label, "blocks": raw_sb[skey], "reconcile_field": recon_field})
        overdraft_range = sections.get("overdraft")
        commitment_range = sections.get("commitment_fees")

    saaodb_res = _parse_saaodb(pdf_path, fiscal_year, conn, registry, blocks=saaodb_blocks)
    sched_res = _parse_schedules(pdf_path, fiscal_year, conn, registry, sched_specs=sched_specs)
    sched4_res = _parse_schedule4_overdraft(pdf_path, fiscal_year, conn, registry, page_range=overdraft_range)
    sched21_res = _parse_schedule21_commitment_fees(pdf_path, fiscal_year, conn, registry, page_range=commitment_range)
    conn.commit()
    return {
        "saaodb": saaodb_res,
        "schedules": sched_res,
        "schedule_4_overdraft": sched4_res,
        "schedule_21_commitment_fees": sched21_res,
    }

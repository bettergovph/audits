#!/usr/bin/env python3
"""
Idempotent financial QA remediation for data/nga_financials.sqlite.

Fixes PDF-verified extraction & ingestion defects without altering official COA
source figures:
  1. Remove pseudo-department Grand Total rows (`Unknown_0`, `Unknown_1`, `Total 0`)
     that double-counted CY 2014-2015 Revenue, Expenses, and Ending Cash.
  2. Merge split/garbled department headers (DILG typo, CHR/MMDA, NEDA/PCOO,
     DICT, ARMM, DHSUD, JLEC, Press Secretary, and regex-matched SUCs/OEO
     trailing-number rows) into canonical department IDs.
  3. Backfill CY 2014-2025 `net_assets_equity_php` and fix CY 2015 DOF /
     CY 2017 DOLE from `nga_dept_fs_lines` (`NET ASSETS/EQUITY`).
  4. Fix CY 2014 Non-Current Liabilities (`Total Non--Current Liabilities` double
     hyphen missed by extractor) across 18 departments.
  5. Recover pre-2014 `net_assets_equity_php` (CY 2009-2013) from exact matches in
     `nga_dept_fs_lines`, and recover the 8 CY 2011 departments whose `total_assets_php`
     dropped to trailing cents (`DOF`, `SUCs`, `DOE`, `DENR`, `ARMM`, `OMB`, `CHR`,
     `Pasig River Rehabilitation Commission`) via `TOTAL LIABILITIES + EQUITY`
     verified against `2011_NGA_Volume_I-B.pdf p.35`.
  6. Remediate `nga_agency_saaodb`:
     - Restore CY 2021 DPWH Office of the Secretary `disbursements_total_php`
       (PHP 403.78B, verified against `obligations - unpaid` & parent dept row).
     - Merge CY 2016 split Part II Obligations rows (`p.347-354`, 311 rows) onto
       their corresponding Part I Allotments `agency` rows (1-to-1 match) and
       clean up the empty CY 2016 `Department of the Interior and` stub row.
     - Reclassify `AFP-GHQ` / `AFP - General Headquarters` subtotal rows (when
       equal to GHQ Proper + Med Center + PMA + PSG) as `row_level='sub_department'`.
     - Remove 2017-2024 Part II wrapped duplicate `agency` rows where
       `obligations_total_php = 0` and an identical allotment row already exists
       under the same department, plus coalesce CY 2024 AFP Med Center obligations
       from its wrapped continuation pair on `p.443` and fix CY 2017 DICT
       `Technology Office of the Secretary` (`row_level='agency'`).
  7. Fix CY 2022 `nga_agency_schedules` `advances_officers_php` 1,000x scaling bug
     where dividing by 1,000 restores exact `advances_total_php`.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "nga_financials.sqlite"

SUMMARY_NUM_COLS = [
    "total_assets_php",
    "current_assets_php",
    "non_current_assets_php",
    "total_liabilities_php",
    "current_liabilities_php",
    "non_current_liabilities_php",
    "net_assets_equity_php",
    "total_revenue_php",
    "total_operating_expenses_php",
    "surplus_current_ops_php",
    "net_assistance_subsidy_php",
    "surplus_deficit_php",
    "net_cash_operating_php",
    "net_cash_investing_php",
    "net_cash_financing_php",
    "cash_ending_php",
]

# Verified split / garbled department_id -> canonical department_id
SPLIT_DEPT_MAP: dict[int, int] = {
    67: 16,   # "Department of the the Interior and Local Government" -> DILG
    437: 16,  # "Department of the Interior and" -> DILG
    39: 14,   # "Department of Human Settlements and Urban Develoment" -> DHSUD
    66: 36,   # "Metro Manila Development Authority" -> MMDA
    71: 36,   # "Commission Metropolitan Manila Development Authority" -> MMDA
    70: 35,   # "on Human Rights" -> CHR
    42: 27,   # "National Economic and Communications Development Authority" -> DEPDev
    44: 27,   # "National Development Authority" -> DEPDev
    436: 27,  # "National Economic and Dev't Authority" -> DEPDev
    43: 28,   # "Presidential Operations Office" -> PCO
    45: 28,   # "Presidential Economic and Communications Operations Office" -> PCO
    40: 28,   # "Ofiice of the Press Secretary" -> PCO
    345: 283, # "Autonomous Regions in Muslim Mindanao" -> ARMM
    64: 15,   # "Department of Information and Communications" -> DICT
    346: 15,  # "Department Information and Communications Technology" -> DICT
    413: 15,  # "Technology Office of the Secretary" -> DICT
    713: 38,  # "Legislative-Executive Dev't Advisory Council" -> JLEC
    949: 38,  # "Legislative Exec. Devt. Advisory Council" -> JLEC
}


def _norm(text: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def remove_pseudo_departments(conn: sqlite3.Connection) -> int:
    """Remove Unknown_* and Total_* grand-total rows accidentally ingested as departments."""
    bad_ids = [
        r[0]
        for r in conn.execute(
            """
            SELECT id FROM nga_departments
            WHERE id IN (416, 844, 951)
               OR LOWER(TRIM(canonical_name)) GLOB 'unknown_[0-9]*'
               OR LOWER(TRIM(canonical_name)) GLOB 'total [0-9]*'
               OR LOWER(TRIM(canonical_name)) LIKE 'net receipts/payments%'
            """
        ).fetchall()
    ]
    removed = 0
    if bad_ids:
        ph = ",".join("?" * len(bad_ids))
        removed += conn.execute(
            f"DELETE FROM nga_dept_financial_summary WHERE department_id IN ({ph})",
            bad_ids,
        ).rowcount
        conn.execute(
            f"DELETE FROM nga_dept_fs_lines WHERE department_id IN ({ph})",
            bad_ids,
        )
    removed += conn.execute(
        """
        DELETE FROM nga_dept_financial_summary
        WHERE LOWER(TRIM(COALESCE(raw_dept_name, ''))) IN ('unknown_0', 'unknown_1', 'total 0')
        """
    ).rowcount
    return removed


def _merge_agencies(conn: sqlite3.Connection, old_dept_id: int, canon_dept_id: int) -> None:
    """Reassign nga_agencies from old_dept_id to canon_dept_id, deduplicating colliding canonical_names."""
    agency_ref_tables = (
        "nga_agency_aliases",
        "nga_agency_saaodb",
        "nga_agency_schedules",
        "nga_overdraft_allotments",
        "nga_commitment_fees",
        "nga_audit_opinions",
        "nga_audit_findings",
        "nga_prior_year_recs",
    )
    old_agencies = conn.execute(
        "SELECT id, canonical_name FROM nga_agencies WHERE department_id = ?",
        (old_dept_id,),
    ).fetchall()
    for oa in old_agencies:
        dup = conn.execute(
            "SELECT id FROM nga_agencies WHERE department_id = ? AND canonical_name = ?",
            (canon_dept_id, oa["canonical_name"]),
        ).fetchone()
        if dup is None:
            conn.execute(
                "UPDATE nga_agencies SET department_id = ? WHERE id = ?",
                (canon_dept_id, oa["id"]),
            )
        else:
            for ref_tbl in agency_ref_tables:
                conn.execute(
                    f"UPDATE {ref_tbl} SET agency_id = ? WHERE agency_id = ?",
                    (dup["id"], oa["id"]),
                )
            conn.execute("DELETE FROM nga_agencies WHERE id = ?", (oa["id"],))


def merge_department_id(conn: sqlite3.Connection, old_id: int, canon_id: int, canon_name: str) -> int:
    """Merge all references from old_id into canonical canon_id safely."""
    merged_summary = 0
    old_rows = conn.execute(
        "SELECT * FROM nga_dept_financial_summary WHERE department_id = ? ORDER BY fiscal_year",
        (old_id,),
    ).fetchall()

    for old_r in old_rows:
        yr = old_r["fiscal_year"]
        existing = conn.execute(
            "SELECT * FROM nga_dept_financial_summary WHERE fiscal_year = ? AND department_id = ?",
            (yr, canon_id),
        ).fetchone()
        if existing is None:
            conn.execute(
                "UPDATE nga_dept_financial_summary SET department_id = ?, raw_dept_name = ? WHERE id = ?",
                (canon_id, canon_name, old_r["id"]),
            )
            merged_summary += 1
        else:
            updates: dict[str, float] = {}
            for col in SUMMARY_NUM_COLS:
                cur_val = existing[col]
                alt_val = old_r[col]
                if (cur_val is None or cur_val == 0.0) and alt_val not in (None, 0.0):
                    updates[col] = alt_val
            if updates:
                set_sql = ", ".join(f"{col} = ?" for col in updates)
                conn.execute(
                    f"UPDATE nga_dept_financial_summary SET {set_sql} WHERE id = ?",
                    [*updates.values(), existing["id"]],
                )
            conn.execute("DELETE FROM nga_dept_financial_summary WHERE id = ?", (old_r["id"],))
            merged_summary += 1

    _merge_agencies(conn, old_id, canon_id)
    for tbl in (
        "nga_dept_fs_lines",
        "nga_agency_saaodb",
        "nga_agency_schedules",
        "nga_overdraft_allotments",
    ):
        conn.execute(f"UPDATE {tbl} SET department_id = ? WHERE department_id = ?", (canon_id, old_id))
    return merged_summary


def consolidate_split_departments(conn: sqlite3.Connection) -> tuple[int, int]:
    """Merge explicit split headers and trailing-number SUCs/OEO junk headers."""
    dynamic_map = dict(SPLIT_DEPT_MAP)
    for r in conn.execute("SELECT id, canonical_name FROM nga_departments WHERE short_code IS NULL"):
        cname = (r["canonical_name"] or "").strip()
        if re.match(r"^State Universities and Colleges\s+[\d,.-]+$", cname, re.I):
            dynamic_map[r["id"]] = 8
        elif re.match(r"^Other Executive Offices\s+[\d,.-]+$", cname, re.I):
            dynamic_map[r["id"]] = 29

    merged_depts = 0
    merged_summaries = 0
    for old_id, canon_id in sorted(dynamic_map.items()):
        if old_id == canon_id:
            continue
        canon_row = conn.execute(
            "SELECT canonical_name FROM nga_departments WHERE id = ?", (canon_id,)
        ).fetchone()
        if not canon_row:
            continue
        # Check if old_id still has any referencing rows
        has_refs = any(
            conn.execute(f"SELECT 1 FROM {t} WHERE department_id = ? LIMIT 1", (old_id,)).fetchone()
            for t in (
                "nga_dept_financial_summary",
                "nga_dept_fs_lines",
                "nga_agency_saaodb",
                "nga_agency_schedules",
                "nga_agencies",
                "nga_overdraft_allotments",
            )
        )
        if not has_refs:
            continue
        merged_summaries += merge_department_id(conn, old_id, canon_id, canon_row["canonical_name"])
        merged_depts += 1

    return merged_depts, merged_summaries


def backfill_modern_equity(conn: sqlite3.Connection) -> int:
    """Populate missing or mismatched CY 2014-2025 net_assets_equity_php from fs_lines."""
    fixed = 0
    rows = conn.execute(
        """
        SELECT id, fiscal_year, department_id, total_assets_php, total_liabilities_php, net_assets_equity_php
        FROM nga_dept_financial_summary
        WHERE fiscal_year >= 2014
          AND total_assets_php IS NOT NULL
          AND total_liabilities_php IS NOT NULL
        """
    ).fetchall()
    for r in rows:
        expected = r["total_assets_php"] - r["total_liabilities_php"]
        tol = max(2000.0, abs(r["total_assets_php"]) * 1e-4)
        cur_eq = r["net_assets_equity_php"]
        if cur_eq is not None and abs(cur_eq - expected) <= tol:
            continue

        lines = conn.execute(
            """
            SELECT line_item, amount_php FROM nga_dept_fs_lines
            WHERE fiscal_year = ? AND department_id = ? AND statement_type = 'sfp'
              AND UPPER(TRIM(line_item)) IN ('TOTAL NET ASSETS/EQUITY', 'NET ASSETS/EQUITY', 'NET ASSETS')
              AND amount_php IS NOT NULL
            ORDER BY line_order DESC
            """,
            (r["fiscal_year"], r["department_id"]),
        ).fetchall()
        chosen = None
        for ln in lines:
            if abs(ln["amount_php"] - expected) <= max(5000.0, abs(r["total_assets_php"]) * 1e-4):
                chosen = ln["amount_php"]
                break
        if chosen is not None:
            conn.execute(
                "UPDATE nga_dept_financial_summary SET net_assets_equity_php = ? WHERE id = ?",
                (chosen, r["id"]),
            )
            fixed += 1
    return fixed


def fix_2014_non_current_liabilities(conn: sqlite3.Connection) -> int:
    """Recover CY 2014 non_current_liabilities_php missed due to 'Total Non--Current Liabilities'."""
    fixed = 0
    rows = conn.execute(
        """
        SELECT id, department_id, current_liabilities_php, non_current_liabilities_php, total_liabilities_php
        FROM nga_dept_financial_summary
        WHERE fiscal_year = 2014
          AND current_liabilities_php IS NOT NULL
          AND total_liabilities_php IS NOT NULL
        """
    ).fetchall()
    for r in rows:
        tol = max(2000.0, abs(r["total_liabilities_php"]) * 1e-4)
        if (
            r["non_current_liabilities_php"] is not None
            and abs((r["current_liabilities_php"] + r["non_current_liabilities_php"]) - r["total_liabilities_php"]) <= tol
        ):
            continue
        lines = conn.execute(
            """
            SELECT amount_php FROM nga_dept_fs_lines
            WHERE fiscal_year = 2014 AND department_id = ? AND statement_type = 'sfp'
              AND LOWER(REPLACE(line_item, '--', '-')) LIKE '%total non-current liabilities%'
              AND amount_php IS NOT NULL
            ORDER BY line_order DESC
            """,
            (r["department_id"],),
        ).fetchall()
        for ln in lines:
            if abs((r["current_liabilities_php"] + ln["amount_php"]) - r["total_liabilities_php"]) <= max(
                5000.0, abs(r["total_liabilities_php"]) * 1e-4
            ):
                conn.execute(
                    "UPDATE nga_dept_financial_summary SET non_current_liabilities_php = ? WHERE id = ?",
                    (ln["amount_php"], r["id"]),
                )
                fixed += 1
                break
    return fixed


def recover_pre2014_equity_and_2011_assets(conn: sqlite3.Connection) -> tuple[int, int]:
    """
    Recover missing pre-2014 net_assets_equity_php (2009-2013) where fs_lines gives an
    exact A - L = E match, plus recover CY 2011 assets that truncated to cents in Vol I-B.
    """
    recovered_eq = 0
    recovered_2011 = 0

    # 1. Recover CY 2011 truncated total_assets_php (<= 1M despite Liabilities > 1M or CA > 100M)
    rows_2011 = conn.execute(
        """
        SELECT id, department_id, total_assets_php, current_assets_php, total_liabilities_php, net_assets_equity_php
        FROM nga_dept_financial_summary
        WHERE fiscal_year = 2011
          AND COALESCE(total_assets_php, 0) < 1e6
          AND (COALESCE(total_liabilities_php, 0) > 1e6 OR COALESCE(current_assets_php, 0) > 1e6)
        """
    ).fetchall()
    for r in rows_2011:
        liab = r["total_liabilities_php"]
        if liab is None:
            liab_row = conn.execute(
                """
                SELECT amount_php FROM nga_dept_fs_lines
                WHERE fiscal_year = 2011 AND department_id = ? AND statement_type = 'sfp'
                  AND UPPER(TRIM(line_item)) = 'TOTAL LIABILITIES' AND amount_php IS NOT NULL
                ORDER BY line_order DESC LIMIT 1
                """,
                (r["department_id"],),
            ).fetchone()
            liab = liab_row["amount_php"] if liab_row else None

        eq_row = conn.execute(
            """
            SELECT amount_php FROM nga_dept_fs_lines
            WHERE fiscal_year = 2011 AND department_id = ? AND statement_type = 'sfp'
              AND (UPPER(TRIM(line_item)) LIKE '%GOVERNMENT EQUITY%' OR UPPER(TRIM(line_item)) IN ('TOTAL EQUITY', 'EQUITY'))
              AND amount_php IS NOT NULL AND amount_php != 0
            ORDER BY line_order DESC LIMIT 1
            """,
            (r["department_id"],),
        ).fetchone()
        tle_row = conn.execute(
            """
            SELECT amount_php FROM nga_dept_fs_lines
            WHERE fiscal_year = 2011 AND department_id = ? AND statement_type = 'sfp'
              AND UPPER(TRIM(line_item)) LIKE 'TOTAL LIABILITIES AND EQUITY%'
              AND amount_php IS NOT NULL AND amount_php > 1e6
            ORDER BY line_order DESC LIMIT 1
            """,
            (r["department_id"],),
        ).fetchone()

        if liab is not None and eq_row is not None:
            cand_assets = round(liab + eq_row["amount_php"], 2)
            # Confirm against TLE if TLE > 1M, or require cand_assets > current_assets_php
            tle_ok = tle_row is None or abs(tle_row["amount_php"] - cand_assets) <= max(5000.0, cand_assets * 1e-3)
            ca_ok = cand_assets >= (r["current_assets_php"] or 0.0) * 0.99
            if tle_ok and ca_ok and cand_assets > 1e6:
                conn.execute(
                    """
                    UPDATE nga_dept_financial_summary
                    SET total_assets_php = ?, total_liabilities_php = ?, net_assets_equity_php = ?
                    WHERE id = ?
                    """,
                    (cand_assets, liab, eq_row["amount_php"], r["id"]),
                )
                recovered_2011 += 1

    # 2. Recover missing net_assets_equity_php in CY 2005-2013 ONLY when exact A - L = E match exists in fs_lines
    rows_hist = conn.execute(
        """
        SELECT id, fiscal_year, department_id, total_assets_php, total_liabilities_php, net_assets_equity_php
        FROM nga_dept_financial_summary
        WHERE fiscal_year BETWEEN 2005 AND 2013
          AND COALESCE(net_assets_equity_php, 0) = 0
          AND total_assets_php IS NOT NULL AND total_assets_php > 1e6
          AND total_liabilities_php IS NOT NULL
        """
    ).fetchall()
    for r in rows_hist:
        expected = r["total_assets_php"] - r["total_liabilities_php"]
        lines = conn.execute(
            """
            SELECT amount_php FROM nga_dept_fs_lines
            WHERE fiscal_year = ? AND department_id = ? AND statement_type = 'sfp'
              AND (UPPER(TRIM(line_item)) LIKE '%EQUITY%' OR UPPER(TRIM(line_item)) LIKE '%NET ASSETS%')
              AND amount_php IS NOT NULL AND amount_php != 0
            ORDER BY line_order DESC
            """,
            (r["fiscal_year"], r["department_id"]),
        ).fetchall()
        for ln in lines:
            if abs(ln["amount_php"] - expected) <= max(5000.0, abs(r["total_assets_php"]) * 5e-4):
                conn.execute(
                    "UPDATE nga_dept_financial_summary SET net_assets_equity_php = ? WHERE id = ?",
                    (ln["amount_php"], r["id"]),
                )
                recovered_eq += 1
                break

    return recovered_2011, recovered_eq


def remediate_saaodb(conn: sqlite3.Connection) -> dict[str, int]:
    """Fix CY 2021 DPWH disbursements, CY 2016 split obligations, AFP-GHQ subtotals, and Part II duplicates."""
    stats = {"dpwh_2021": 0, "saaodb_2016_merged": 0, "dict_2017_fixed": 0, "afp_ghq_subdept": 0, "wrapped_dups_removed": 0}

    # 1. CY 2021 DPWH Office of the Secretary missing disbursements (PHP 403,776,878,200)
    dpwh_dept = conn.execute(
        """
        SELECT obligations_total_php, disbursements_total_php, unpaid_obligations_total_php, disbursement_rate_pct
        FROM nga_agency_saaodb
        WHERE fiscal_year = 2021 AND department_id = 21 AND row_level = 'department'
        LIMIT 1
        """
    ).fetchone()
    dpwh_osec = conn.execute(
        """
        SELECT id, obligations_total_php, disbursements_total_php, unpaid_obligations_total_php
        FROM nga_agency_saaodb
        WHERE fiscal_year = 2021 AND department_id = 21 AND row_level = 'agency'
          AND raw_name = 'Office of the Secretary'
          AND COALESCE(disbursements_total_php, 0) = 0
          AND obligations_total_php > 600e9
        LIMIT 1
        """
    ).fetchone()
    if dpwh_dept and dpwh_osec and dpwh_dept["disbursements_total_php"]:
        expected_disb = round(dpwh_osec["obligations_total_php"] - dpwh_osec["unpaid_obligations_total_php"], 2)
        if abs(expected_disb - dpwh_dept["disbursements_total_php"]) < 10000:
            rate = round((expected_disb / dpwh_osec["obligations_total_php"]) * 100.0, 2)
            conn.execute(
                """
                UPDATE nga_agency_saaodb
                SET disbursements_total_php = ?, disbursement_rate_pct = ?
                WHERE id = ?
                """,
                (expected_disb, rate, dpwh_osec["id"]),
            )
            stats["dpwh_2021"] = 1

    # 2. CY 2016 split Part II Obligations rows (p.347-354) -> merge onto Part I Allotments agency rows (311-to-311)
    p1_ag = conn.execute(
        """
        SELECT * FROM nga_agency_saaodb
        WHERE fiscal_year = 2016 AND source_page <= 346 AND row_level = 'agency' AND allotments_total_php IS NOT NULL
        ORDER BY id
        """
    ).fetchall()
    p2_ob = conn.execute(
        """
        SELECT * FROM nga_agency_saaodb
        WHERE fiscal_year = 2016 AND source_page >= 347 AND row_level != 'grand_total' AND obligations_total_php IS NOT NULL
        ORDER BY id
        """
    ).fetchall()
    if len(p1_ag) == len(p2_ob) and len(p1_ag) == 311:
        # Double-check positional identity before modifying
        verified_pairs = []
        for a, o in zip(p1_ag, p2_ob):
            na, no = _norm(a["raw_name"]), _norm(o["raw_name"])
            name_ok = (na == no) or (na in no) or (no in na) or (len(set(na.split()) & set(no.split())) >= 1)
            val_ok = o["obligations_total_php"] <= (a["allotments_total_php"] or 0.0) * 1.05
            if name_ok and val_ok:
                verified_pairs.append((a, o))
        if len(verified_pairs) == 311:
            ob_cols = [
                "obligations_total_php",
                "unobligated_allotments_total_php",
                "disbursements_total_php",
                "unpaid_obligations_total_php",
                "obligation_rate_pct",
                "disbursement_rate_pct",
            ]
            for a, o in verified_pairs:
                upd = {}
                for col in ob_cols:
                    if (a[col] is None or a[col] == 0.0) and o[col] is not None:
                        upd[col] = o[col]
                if upd:
                    sql = ", ".join(f"{c} = ?" for c in upd)
                    conn.execute(f"UPDATE nga_agency_saaodb SET {sql} WHERE id = ?", [*upd.values(), a["id"]])
                conn.execute("DELETE FROM nga_agency_saaodb WHERE id = ?", (o["id"],))
                stats["saaodb_2016_merged"] += 1
            # Remove empty CY 2016 Part II "Department of the Interior and" department stub
            conn.execute(
                """
                DELETE FROM nga_agency_saaodb
                WHERE fiscal_year = 2016 AND row_level = 'department'
                  AND allotments_total_php IS NULL AND obligations_total_php IS NULL
                """
            )

    # 3. CY 2017 DICT "Technology Office of the Secretary" misclassified as department -> agency 'Office of the Secretary'
    res_dict = conn.execute(
        """
        UPDATE nga_agency_saaodb
        SET row_level = 'agency',
            raw_dept_name = 'Department of Information and Communications Technology',
            raw_name = 'Office of the Secretary'
        WHERE fiscal_year = 2017 AND department_id = 15 AND row_level = 'department'
          AND raw_name = 'Technology Office of the Secretary'
          AND EXISTS (
              SELECT 1 FROM nga_agency_saaodb x
              WHERE x.fiscal_year = 2017 AND x.department_id = 15 AND x.row_level = 'department'
                AND x.raw_name LIKE 'Department of Information and Communications%'
          )
        """
    )
    stats["dict_2017_fixed"] = res_dict.rowcount

    # 4. Remove redundant AFP-GHQ intermediate subtotal rows (when equal to GHQ Proper + Med Center + PMA + PSG)
    for r in conn.execute(
        """
        SELECT id, fiscal_year, department_id, raw_name, allotments_total_php
        FROM nga_agency_saaodb
        WHERE row_level = 'agency'
          AND (raw_name = 'AFP-GHQ'
               OR raw_name LIKE '%AFP-General Headquarters%'
               OR raw_name = 'AFP - General Headquarters')
        """
    ).fetchall():
        children = conn.execute(
            """
            SELECT SUM(COALESCE(allotments_total_php, 0))
            FROM nga_agency_saaodb
            WHERE fiscal_year = ? AND department_id = ? AND row_level = 'agency' AND id != ?
              AND (raw_name LIKE '%General Headquarters%Proper%'
                   OR raw_name = 'Armed Forces of the Philippines - General Headquarters'
                   OR raw_name LIKE '%GHQ Armed Forces of the Philippines Medical%'
                   OR raw_name LIKE '%GHQ Philippine Military Academy%'
                   OR raw_name LIKE '%GHQ Presidential Security Group%')
              AND raw_name != 'AFP - GHQ Armed Forces of the Philippines'
            """,
            (r["fiscal_year"], r["department_id"], r["id"]),
        ).fetchone()[0]
        if children and r["allotments_total_php"] and abs(children - r["allotments_total_php"]) <= max(
            1e6, r["allotments_total_php"] * 5e-3
        ):
            conn.execute("DELETE FROM nga_agency_saaodb WHERE id = ?", (r["id"],))
            stats["afp_ghq_subdept"] += 1

    # 5. Coalesce CY 2024 AFP Med Center obligations from its wrapped continuation row on p.443
    med_main = conn.execute(
        """
        SELECT id, allotments_total_php FROM nga_agency_saaodb
        WHERE fiscal_year = 2024 AND department_id = 20 AND row_level = 'agency'
          AND raw_name LIKE 'AFP - GHQ Armed Forces of the Philippines Medical Center%'
          AND COALESCE(obligations_total_php, 0) = 0
        LIMIT 1
        """
    ).fetchone()
    med_cont = conn.execute(
        """
        SELECT id, obligations_total_php, unobligated_allotments_total_php, disbursements_total_php, unpaid_obligations_total_php
        FROM nga_agency_saaodb
        WHERE fiscal_year = 2024 AND department_id = 20 AND source_page = 443 AND raw_name = 'Medical Center'
        LIMIT 1
        """
    ).fetchone()
    if med_main and med_cont and med_cont["obligations_total_php"]:
        ob_rate = round((med_cont["obligations_total_php"] / med_main["allotments_total_php"]) * 100.0, 2) if med_main["allotments_total_php"] else None
        conn.execute(
            """
            UPDATE nga_agency_saaodb
            SET obligations_total_php = ?, unobligated_allotments_total_php = ?,
                disbursements_total_php = ?, unpaid_obligations_total_php = ?, obligation_rate_pct = ?
            WHERE id = ?
            """,
            (
                med_cont["obligations_total_php"],
                med_cont["unobligated_allotments_total_php"],
                med_cont["disbursements_total_php"],
                med_cont["unpaid_obligations_total_php"],
                ob_rate,
                med_main["id"],
            ),
        )
        conn.execute(
            """
            DELETE FROM nga_agency_saaodb
            WHERE fiscal_year = 2024 AND department_id = 20 AND source_page = 443
              AND raw_name IN ('AFP - GHQ Armed Forces of the Philippines', 'Medical Center')
            """
        )
        stats["wrapped_dups_removed"] += 2

    # 6. Remove CY 2017-2025 Part II wrapped duplicate agency rows (ob=0 + exact allotment match to earlier agency row)
    dup_ids = [
        r[0]
        for r in conn.execute(
            """
            SELECT b.id
            FROM nga_agency_saaodb b
            JOIN nga_agency_saaodb a
              ON a.fiscal_year = b.fiscal_year
             AND a.department_id = b.department_id
             AND a.row_level = 'agency'
             AND a.id < b.id
             AND ABS(COALESCE(a.allotments_total_php, 0) - COALESCE(b.allotments_total_php, 0)) < 100
             AND COALESCE(b.allotments_total_php, 0) > 1e5
            WHERE b.fiscal_year >= 2017
              AND b.row_level = 'agency'
              AND COALESCE(b.obligations_total_php, 0) = 0
            """
        ).fetchall()
    ]
    for did in dup_ids:
        # Also remove preceding zero/zero wrapped first-line stub if on the exact same page & dept
        stub = conn.execute(
            """
            SELECT p.id FROM nga_agency_saaodb p
            JOIN nga_agency_saaodb cur ON cur.id = ?
            WHERE p.id = cur.id - 1
              AND p.fiscal_year = cur.fiscal_year
              AND p.department_id = cur.department_id
              AND p.source_page = cur.source_page
              AND p.row_level = 'agency'
              AND COALESCE(p.allotments_total_php, 0) = 0
              AND COALESCE(p.obligations_total_php, 0) = 0
            """,
            (did,),
        ).fetchone()
        if stub:
            conn.execute("DELETE FROM nga_agency_saaodb WHERE id = ?", (stub["id"],))
            stats["wrapped_dups_removed"] += 1
        conn.execute("DELETE FROM nga_agency_saaodb WHERE id = ?", (did,))
        stats["wrapped_dups_removed"] += 1

    return stats


def fix_cy2022_schedule_advances(conn: sqlite3.Connection) -> int:
    """Fix 1,000x scaling bug on advances_officers_php in CY 2022 nga_agency_schedules."""
    fixed = 0
    rows = conn.execute(
        """
        SELECT id, advances_total_php, advances_operating_php, advances_payroll_php,
               advances_sdo_php, advances_officers_php
        FROM nga_agency_schedules
        WHERE fiscal_year = 2022
          AND advances_total_php IS NOT NULL AND advances_total_php > 0
          AND advances_officers_php IS NOT NULL AND advances_officers_php > 0
        """
    ).fetchall()
    for r in rows:
        other = (r["advances_operating_php"] or 0.0) + (r["advances_payroll_php"] or 0.0) + (r["advances_sdo_php"] or 0.0)
        unscaled_sum = other + r["advances_officers_php"]
        scaled_sum = other + (r["advances_officers_php"] / 1000.0)
        tol = max(10000.0, abs(r["advances_total_php"]) * 1e-3)
        if abs(unscaled_sum - r["advances_total_php"]) > tol * 10 and abs(scaled_sum - r["advances_total_php"]) <= tol:
            conn.execute(
                "UPDATE nga_agency_schedules SET advances_officers_php = ? WHERE id = ?",
                (round(r["advances_officers_php"] / 1000.0, 2), r["id"]),
            )
            fixed += 1
    return fixed


def apply_all_remediations(conn: sqlite3.Connection) -> dict[str, int]:
    """Run all idempotent NGA remediations on an open sqlite3 connection."""
    conn.row_factory = sqlite3.Row
    n_pseudo = remove_pseudo_departments(conn)
    n_depts, n_sums = consolidate_split_departments(conn)
    n_eq = backfill_modern_equity(conn)
    n_ncl = fix_2014_non_current_liabilities(conn)
    n_2011, n_pre14_eq = recover_pre2014_equity_and_2011_assets(conn)
    saa_stats = remediate_saaodb(conn)
    n_adv = fix_cy2022_schedule_advances(conn)
    conn.commit()
    return {
        "pseudo_dept_rows_removed": n_pseudo,
        "split_depts_merged": n_depts,
        "split_dept_summaries_merged": n_sums,
        "modern_equity_backfilled": n_eq,
        "cy2014_ncl_fixed": n_ncl,
        "cy2011_assets_recovered": n_2011,
        "pre2014_equity_recovered": n_pre14_eq,
        "cy2022_advances_rescaled": n_adv,
        **saa_stats,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Remediate verified NGA SQLite QA defects")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = parser.parse_args()

    conn = sqlite3.connect(str(args.db))
    summary = apply_all_remediations(conn)
    print("NGA QA Remediation complete:")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    conn.close()


if __name__ == "__main__":
    main()

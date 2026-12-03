#!/usr/bin/env python3
"""
Idempotent financial & entity-linkage QA remediation for data/lgu_financials.sqlite.

Fixes PDF-verified extraction defects and PSGC collisions without altering
official COA-printed source figures:
  1. Fix 3 verified negative `expenses_php` sign flips where COA printed expenses
     inside parentheses as a subtraction indicator (CY 2010 Benguet, CY 2010
     Ifugao, CY 2012 Guimaras), and recompute `surplus_check_diff_php`.
  2. Fix CY 2008 Santiago City truncated `equity_php` (`2,487,38` -> `2,487,378`
     thousand PHP = PHP 2,487,378,000, verified against `2008_Volume_III.pdf
     p.167` via Assets - Liabilities and 2007 Equity + Variance), and recompute
     `equity_check_diff_php`.
  3. Resolve same-year non-zero-asset `psgc_code` collisions in `lgus` so
     `build_web_data.py` never drops real LGUs (`R. Magsaysay` in Lanao del Norte,
     `Caramoran` in Catanduanes, `New Lucena` in Iloilo, `Santa Rosa` in Laguna,
     `San Pedro` in Laguna, `Isabel` in Leyte, plus clearing wrong cross-province
     bleed PSGC codes on `6524`, `5012`, `3088`, `3120`, `3401`, `5763`, `6128`).
  4. Remove the 3 empty CY 2012 `'Sub-Total'` rows in `barangay_financial_profiles`
     and link unlinked (`lgu_id IS NULL`) barangay rows to their canonical parent
     `lgus.lgu_id` using normalized name + province/region matching.
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import unicodedata
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "lgu_financials.sqlite"

# Exact verified PSGC reassignments: lgu_id -> new psgc_code (or None to clear bleed collision)
PSGC_REPAIRS: dict[int, str | None] = {
    1096: "1003511000",  # R. Magsaysay, Lanao del Norte -> Magsaysay, Lanao del Norte
    1421: "0502004000",  # Caramoan, Catanduanes -> Caramoran, Catanduanes
    1819: "0603032000",  # Lucena, Iloilo -> New Lucena, Iloilo
    5008: "0403428000",  # Santa Rosa, Rizal (2002-2003 bleed) -> Santa Rosa, Laguna
    5005: "0403425000",  # San Pedro, Rizal (2002-2005 bleed) -> San Pedro, Laguna
    5660: "0803722000",  # Isabela, Leyte (2005) -> Isabel, Leyte
    6524: None,          # Municipality Of Pateros (city table 2008-2012) collides with muni Pateros
    5012: None,          # San Jose, Rizal (2002-2007 bleed) collided with San Jose, Batangas
    3088: None,          # San Isidro (, R13) collided with San Isidro, Surigao del Norte
    3120: None,          # Tubod (, R13) collided with Tubod, Surigao del Norte
    3401: None,          # Tubaran, Basilan (2003) collided with Tubaran, Lanao del Sur
    5763: None,          # Kalayaan, Rizal (2004) collided with Kalayaan, Laguna
    6128: None,          # Taytay, Quezon (2006) collided with Taytay, Rizal
}

# Explicit normalized overrides for tricky barangay parent names: (norm_name, norm_prov) -> lgu_id
EXPLICIT_BARANGAY_PARENT: dict[tuple[str, str], int] = {
    ("trece martirez city", "cavite"): 1669,
    ("trece martirez", "cavite"): 1669,
    ("lapu lapu city", "cebu"): 1808,
    ("lapulapu city", "cebu"): 1808,
    ("general trias ity", "cavite"): 1852,
    ("general trias", "cavite"): 1852,
    ("bacolod kalawi", "lanao del sur"): 1300,
    ("bacolod kalawi bacolod grande", "lanao del sur"): 1300,
    ("ditsaan ramain", "lanao del sur"): 1304,
    ("lumba bayabao", "lanao del sur"): 1308,
    ("lumba bayabao maguing", "lanao del sur"): 1308,
    ("kapitagan", "lanao del sur"): 1307,
    ("kapatagan", "lanao del sur"): 1307,
    ("amai manabilang bumbaran", "lanao del sur"): 1880,
    ("hadji muhtamad ajul", "basilan"): 1955,
    ("hj muhtamad", "basilan"): 1955,
    ("hadji mohammad", "basilan"): 1480,
    ("tabuanlasa", "basilan"): 1485,
    ("isabela city", "zamboanga sibugay"): 1809,
    ("isabela city", "basilan"): 1809,
    ("cotabato city", "maguindanao del norte"): 1814,
    ("cotabato city", "maguindanao"): 1814,
    ("malidegao", "geographical area"): 1959,
    ("kadayangan", "geographical area"): 1956,
    ("kapalawan", "geographical area"): 1957,
    ("ligawasan", "geographical area"): 1958,
    ("nabalawag", "geographical area"): 1960,
    ("old kaabakan", "geographical area"): 1961,
    ("pahamuddin", "geographical area"): 1962,
    ("tugunan", "geographical area"): 1963,
    ("taliyasan", "misamis oriental"): 1137,
    ("jetafe", "bohol"): 818,
    ("sirawan", "zamboanga del norte"): 1027,
    ("datu saudi uy ampatuanuan", "maguindanao"): 1411,
    ("dinaig", "maguindanao"): 1390,
}


def _norm(s: str | None) -> str:
    txt = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode("ascii")
    txt = txt.lower().strip()
    txt = re.sub(r"[^a-z0-9]+", " ", txt).strip()
    return txt


def _norm_place(s: str | None) -> str:
    n = _norm(s)
    n = re.sub(r"\b(city|municipality|province|of)\b", " ", n)
    n = re.sub(r"\bgen\b", "general", n)
    n = re.sub(r"\bsto\b", "santo", n)
    n = re.sub(r"\bsta\b", "santa", n)
    n = re.sub(r"\bs k\b", "sultan kudarat", n)
    return re.sub(r"\s+", " ", n).strip()


def fix_negative_expenses(conn: sqlite3.Connection) -> int:
    """Fix CY 2010 Benguet/Ifugao and CY 2012 Guimaras parenthesized positive expenses."""
    fixed = 0
    rows = conn.execute(
        """
        SELECT p.profile_id, p.fiscal_year, p.raw_lgu_name, p.revenue_php, p.expenses_php,
               p.net_financial_assistance_subsidy_php, p.net_other_non_operating_income_php,
               p.surplus_deficit_php
        FROM lgu_financial_profiles p
        WHERE p.lgu_type = 'province'
          AND p.expenses_php < -1000
          AND ((p.fiscal_year = 2010 AND (UPPER(p.raw_lgu_name) LIKE '%BENGUET%' OR UPPER(p.raw_lgu_name) LIKE '%IFUGAO%'))
               OR (p.fiscal_year = 2012 AND UPPER(p.raw_lgu_name) LIKE '%GUIMARAS%'))
        """
    ).fetchall()
    for r in rows:
        pos_exp = abs(r["expenses_php"])
        lhs = (
            (r["revenue_php"] or 0.0)
            - pos_exp
            + (r["net_financial_assistance_subsidy_php"] or 0.0)
            + (r["net_other_non_operating_income_php"] or 0.0)
        )
        surp_diff = round(lhs - (r["surplus_deficit_php"] or 0.0), 2)
        conn.execute(
            """
            UPDATE lgu_financial_profiles
            SET expenses_php = ?, surplus_check_diff_php = ?
            WHERE profile_id = ?
            """,
            (pos_exp, surp_diff, r["profile_id"]),
        )
        fixed += 1
    return fixed


def fix_2008_santiago_equity(conn: sqlite3.Connection) -> int:
    """Fix CY 2008 Santiago City truncated Equity (`2,487,38` -> `2,487,378` thousand PHP)."""
    row = conn.execute(
        """
        SELECT p.profile_id, p.assets_php, p.liabilities_php, p.equity_php
        FROM lgu_financial_profiles p
        JOIN lgus l ON l.lgu_id = p.lgu_id
        WHERE p.fiscal_year = 2008
          AND p.lgu_type = 'city'
          AND LOWER(l.canonical_name) = 'santiago'
          AND ABS(p.assets_php - 2607052000.0) < 10000
          AND ABS(p.liabilities_php - 119674000.0) < 10000
          AND ABS(p.equity_php - 248738000.0) < 10000
        LIMIT 1
        """
    ).fetchone()
    if not row:
        return 0
    exact_eq = round(row["assets_php"] - row["liabilities_php"], 2)  # 2,487,378,000.0
    conn.execute(
        """
        UPDATE lgu_financial_profiles
        SET equity_php = ?, equity_check_diff_php = 0.0
        WHERE profile_id = ?
        """,
        (exact_eq, row["profile_id"]),
    )
    return 1


def fix_psgc_collisions(conn: sqlite3.Connection) -> int:
    """Fix verified cross-province PSGC collisions in lgus."""
    fixed = 0
    for lgu_id, new_psgc in PSGC_REPAIRS.items():
        cur = conn.execute("SELECT psgc_code FROM lgus WHERE lgu_id = ?", (lgu_id,)).fetchone()
        if not cur:
            continue
        if cur["psgc_code"] != new_psgc:
            conn.execute("UPDATE lgus SET psgc_code = ? WHERE lgu_id = ?", (new_psgc, lgu_id))
            fixed += 1
    return fixed


def _ensure_missing_lgu_lookup(conn: sqlite3.Connection) -> tuple[dict, dict, dict]:
    by_name_prov: dict[tuple[str, str], list[tuple[int, int, str]]] = defaultdict(list)
    by_name_reg: dict[tuple[str, str], list[tuple[int, int, str]]] = defaultdict(list)
    by_name_only: dict[str, list[tuple[int, int, str]]] = defaultdict(list)

    for r in conn.execute(
        """
        SELECT l.lgu_id, l.lgu_type, l.canonical_name, l.province_name, l.current_region_code,
               (SELECT COUNT(*) FROM lgu_financial_profiles fp WHERE fp.lgu_id = l.lgu_id) AS fp_cnt
        FROM lgus l
        WHERE l.lgu_type IN ('city', 'municipality')
        """
    ).fetchall():
        item = (r["lgu_id"], r["fp_cnt"], r["lgu_type"])
        n_full = _norm(r["canonical_name"])
        n_place = _norm_place(r["canonical_name"])
        prov = _norm_place(r["province_name"])
        reg = (r["current_region_code"] or "").upper()
        for nm in {n_full, n_place}:
            if not nm:
                continue
            by_name_only[nm].append(item)
            if prov:
                by_name_prov[(nm, prov)].append(item)
            if reg:
                by_name_reg[(nm, reg)].append(item)

    for a in conn.execute(
        """
        SELECT a.raw_name, a.raw_province, l.lgu_id, l.lgu_type, l.province_name, l.current_region_code,
               (SELECT COUNT(*) FROM lgu_financial_profiles fp WHERE fp.lgu_id = l.lgu_id) AS fp_cnt
        FROM lgu_aliases a JOIN lgus l ON l.lgu_id = a.lgu_id
        WHERE l.lgu_type IN ('city', 'municipality')
        """
    ).fetchall():
        item = (a["lgu_id"], a["fp_cnt"], a["lgu_type"])
        for nm in {_norm(a["raw_name"]), _norm_place(a["raw_name"])}:
            if not nm:
                continue
            for pv in {_norm_place(a["province_name"]), _norm_place(a["raw_province"])}:
                if pv:
                    by_name_prov[(nm, pv)].append(item)
            if a["current_region_code"]:
                by_name_reg[(nm, a["current_region_code"].upper())].append(item)

    return by_name_prov, by_name_reg, by_name_only


def clean_and_link_barangays(conn: sqlite3.Connection) -> tuple[int, int]:
    """Delete CY 2012 empty Sub-Total rows and link unlinked barangay rows to parent lgus."""
    deleted_subtotals = conn.execute(
        """
        DELETE FROM barangay_financial_profiles
        WHERE LOWER(TRIM(raw_lgu_name)) IN ('sub-total', 'subtotal', 'grand total')
          AND assets_php IS NULL
          AND COALESCE(barangays_with_fs, 0) = 0
        """
    ).rowcount

    # Seed any missing explicit BARMM / SGA lookups dynamically from lgus
    explicit = dict(EXPLICIT_BARANGAY_PARENT)
    for cname, lid in conn.execute(
        """
        SELECT canonical_name, lgu_id FROM lgus
        WHERE lgu_type IN ('city', 'municipality')
          AND province_name IN ('Lanao del Sur', 'Basilan', 'Sulu', 'Maguindanao', 'Maguindanao del Norte', 'Maguindanao del Sur', 'Special Geographic Area (SGA)')
          AND EXISTS (SELECT 1 FROM lgu_financial_profiles fp WHERE fp.lgu_id = lgus.lgu_id)
        """
    ).fetchall():
        explicit.setdefault((_norm(cname), "geographical area"), lid)

    by_name_prov, by_name_reg, by_name_only = _ensure_missing_lgu_lookup(conn)

    def pick_best(cands: list[tuple[int, int, str]]) -> int:
        # Prefer records with financial profiles, then higher profile count
        best = max(cands, key=lambda x: (1 if x[1] > 0 else 0, x[1], 1 if x[2] == "city" else 0, -x[0]))
        return best[0]

    linked = 0
    unlinked_rows = conn.execute(
        """
        SELECT barangay_profile_id, reported_region_code, canonical_region_code, province_name, raw_lgu_name
        FROM barangay_financial_profiles
        WHERE lgu_id IS NULL
        """
    ).fetchall()

    for r in unlinked_rows:
        raw_str = r["raw_lgu_name"] or ""
        stripped_parens = re.sub(r"\([^)]*\)", " ", raw_str).strip()
        n_raw = _norm(raw_str)
        n_place = _norm_place(raw_str)
        n_noparen = _norm_place(stripped_parens)
        n_prov = _norm_place(r["province_name"])
        # Handle COA PDF province bleed where Rizal municipalities sit under province_name='Antipolo City'
        if n_prov == "antipolo":
            n_prov = "rizal"
        regs = {
            (r["canonical_region_code"] or "").upper(),
            (r["reported_region_code"] or "").upper(),
        }
        if "ARMM" in regs:
            regs.add("BARMM")
        if "R04" in regs:
            regs.update({"R04A", "R04B"})
        if "R06" in regs or "R07" in regs:
            regs.add("NIR")
        if "NIR" in regs:
            regs.update({"R06", "R07"})

        target_id = (
            explicit.get((n_raw, n_prov))
            or explicit.get((n_place, n_prov))
            or explicit.get((n_noparen, n_prov))
        )

        if target_id is None:
            for nm in (n_raw, n_place, n_noparen):
                if nm and n_prov and (nm, n_prov) in by_name_prov:
                    target_id = pick_best(by_name_prov[(nm, n_prov)])
                    break

        if target_id is None:
            for nm in (n_raw, n_place, n_noparen):
                for reg in regs:
                    if nm and reg and (nm, reg) in by_name_reg:
                        cands = by_name_reg[(nm, reg)]
                        distinct_ids = {c[0] for c in cands if c[1] > 0} or {c[0] for c in cands}
                        if len(distinct_ids) == 1:
                            target_id = next(iter(distinct_ids))
                            break
                if target_id is not None:
                    break

        if target_id is None:
            for nm in (n_raw, n_place, n_noparen):
                if nm and nm in by_name_only:
                    cands = [c for c in by_name_only[nm] if c[1] > 0]
                    if len({c[0] for c in cands}) == 1:
                        target_id = cands[0][0]
                        break

        if target_id is not None:
            conn.execute(
                "UPDATE barangay_financial_profiles SET lgu_id = ? WHERE barangay_profile_id = ?",
                (target_id, r["barangay_profile_id"]),
            )
            linked += 1

    return deleted_subtotals, linked


def apply_all_remediations(conn: sqlite3.Connection) -> dict[str, int]:
    """Run all idempotent LGU remediations on an open sqlite3 connection."""
    conn.row_factory = sqlite3.Row
    n_exp = fix_negative_expenses(conn)
    n_eq = fix_2008_santiago_equity(conn)
    n_psgc = fix_psgc_collisions(conn)
    n_bsub, n_blink = clean_and_link_barangays(conn)
    conn.commit()
    return {
        "negative_expenses_flipped": n_exp,
        "cy2008_santiago_equity_fixed": n_eq,
        "psgc_collisions_repaired": n_psgc,
        "barangay_subtotals_removed": n_bsub,
        "barangay_parents_linked": n_blink,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Remediate verified LGU SQLite QA defects")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    args = parser.parse_args()

    conn = sqlite3.connect(str(args.db))
    summary = apply_all_remediations(conn)
    print("LGU QA Remediation complete:")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    rem_null = conn.execute("SELECT COUNT(*) FROM barangay_financial_profiles WHERE lgu_id IS NULL").fetchone()[0]
    print(f"  remaining_unlinked_barangay_rows: {rem_null}")
    conn.close()


if __name__ == "__main__":
    main()

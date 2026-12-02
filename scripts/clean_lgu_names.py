#!/usr/bin/env python3
"""
Clean noisy/concatenated LGU names in `data/lgu_financials.sqlite` left over from
multi-line PDF table header wraps (2002-2007), unsubmitted inline rows (2008-2012),
2012 Grand Total label collision, and grouped opinion lines (2018/2021).

Run before enrich_psgc.py / export_and_verify.py / build_web_data.py.
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_part3 as p3  # noqa: E402

HEADER_PREFIX_RES = [
    re.compile(r"^Property,\s*Total\s+Assets\s+Assets\s*(.*)$", re.I),
    re.compile(r"^Collections?\s+Taxes\s+Services\s+Taxes\s+Income\s+Income\s*(.*)$", re.I),
    re.compile(r"^(?:Internal|Allotment|Income)\s+.*\b(?:Income|Allotment|Assets)\s*(.*)$", re.I),
    re.compile(r"^Assets\s+PPE\s*(.*)$", re.I),
]

PURE_DELETE_PATTERNS = [
    re.compile(r"GRAND\s+TOTAL", re.I),
    re.compile(r"SUB[\-\s]?TOTAL", re.I),
    re.compile(r"Difference between totals", re.I),
    re.compile(r"^(?:Income|Allotment|Collections?)$", re.I),
    re.compile(r"^Collection Taxes Services Taxes Income Income$", re.I),
    re.compile(r"^CORDILLERA ADMINISTRATIVE", re.I),
    re.compile(r"^AUTONOMOUS REGION", re.I),
    re.compile(r"^REGION\s+[IVX0-9]", re.I),
]

NOISY_CONCAT_MUN_MAP = {
    "San Roque": "San Roque",
}


def merge_or_rename_lgu(
    conn: sqlite3.Connection,
    old_id: int,
    lgu_type: str,
    province_name: str,
    new_name: str,
) -> str:
    """Merge old_id's fact rows into canonical (lgu_type, province_name, new_name), or rename if none exists."""
    target = conn.execute(
        "SELECT lgu_id FROM lgus WHERE lgu_type=? AND province_name=? AND canonical_name=?",
        (lgu_type, province_name, new_name),
    ).fetchone()

    if target and target[0] == old_id:
        return "unchanged"

    if target:
        new_id = target[0]
        for tbl in ("lgu_financial_profiles", "lgu_historical_line_items", "lgu_audit_opinions", "barangay_financial_profiles"):
            conn.execute(f"UPDATE OR IGNORE {tbl} SET lgu_id=? WHERE lgu_id=?", (new_id, old_id))
            if tbl != "barangay_financial_profiles":
                conn.execute(f"DELETE FROM {tbl} WHERE lgu_id=?", (old_id,))
            else:
                conn.execute(f"UPDATE {tbl} SET lgu_id=NULL WHERE lgu_id=?", (old_id,))
        conn.execute("UPDATE OR IGNORE lgu_aliases SET lgu_id=? WHERE lgu_id=?", (new_id, old_id))
        conn.execute("DELETE FROM lgu_aliases WHERE lgu_id=?", (old_id,))
        conn.execute("DELETE FROM lgus WHERE lgu_id=?", (old_id,))
        return "merged"
    else:
        conn.execute("UPDATE lgus SET canonical_name=? WHERE lgu_id=?", (new_name, old_id))
        return "renamed"


def delete_lgu_everywhere(conn: sqlite3.Connection, lgu_id: int) -> None:
    for tbl in ("lgu_financial_profiles", "lgu_historical_line_items", "lgu_audit_opinions", "lgu_aliases"):
        conn.execute(f"DELETE FROM {tbl} WHERE lgu_id=?", (lgu_id,))
    conn.execute("UPDATE barangay_financial_profiles SET lgu_id=NULL WHERE lgu_id=?", (lgu_id,))
    conn.execute("DELETE FROM lgus WHERE lgu_id=?", (lgu_id,))


def extract_clean_name(lgu_type: str, prov: str, region: str, raw_name: str) -> Optional[str]:
    """Return cleaned canonical name or None if the row should be deleted as non-LGU noise."""
    s = p3.normalize_space(raw_name)
    if not s:
        return None
    for pat in PURE_DELETE_PATTERNS:
        if pat.search(s):
            return None

    # 1. Strip 2002-2007 table header prefixes
    for rx in HEADER_PREFIX_RES:
        m = rx.match(s)
        if m:
            tail = m.group(1).strip()
            if not tail or tail.lower() == "income":
                return None
            # Reject province subtotal labels accidentally sitting in a municipality table
            if lgu_type == "municipality":
                pnorm = p3.normalize_province_name(tail)
                if pnorm in p3.PROVINCE_CURRENT_REGION and tail not in ("Quezon", "Rizal", "Aurora", "San Luis"):
                    return None
                if tail in ("Northern Samar", "North Cotabato", "Camiguin", "Davao Oriental", "Samar", "Capiz", "Kalinga", "Lanao del Norte", "Apayao", "Ifugao", "Pangasinan", "Misamis Occidental", "Sulu", "Pampanga"):
                    return None
            # Strip trailing '/Don M.' etc if cleanly identifiable
            tail = re.sub(r"/Don\s*M\.?$", "", tail, flags=re.I).strip()
            canon = p3.canonicalize_lgu_name(tail, lgu_type, region)
            if lgu_type == "province":
                canon = p3.normalize_province_name(canon)
            return canon or tail

    # 2. 2008-2012 multi-LGU / 'Incomplete data' / 'No data submitted' concatenated rows:
    #    Monetary values on this line belong to the LAST numbered LGU on the line.
    if re.search(r"Incomplete\s+data|No\s+data\s+submitted|\s\d{1,2}\.?\s+[A-Z]", s, re.I):
        # Extract last '<num>[.] <Name>'
        m_last = re.search(r"(?:^|\s)\d{1,2}\.?\s+([A-ZÑ][A-Za-zÀ-ÿñÑ\.\-\s']+)$", s)
        if m_last:
            tail = m_last.group(1).strip()
            canon = p3.canonicalize_lgu_name(tail, lgu_type, region)
            return canon or tail
        return None

    return s


def main() -> None:
    db_path = Path("data/lgu_financials.sqlite")
    conn = sqlite3.connect(db_path)

    rows = conn.execute(
        "SELECT lgu_id, lgu_type, province_name, canonical_name, current_region_code FROM lgus"
    ).fetchall()

    counts = {"deleted": 0, "merged": 0, "renamed": 0, "grouped_opinion_deleted": 0}

    for lgu_id, ltype, prov, cname, reg in rows:
        s = (cname or "").strip()

        # Check explicit noise, empty, header-bleed, or multi-LGU concatenation
        is_suspicious = (
            not s
            or any(p.search(s) for p in PURE_DELETE_PATTERNS)
            or any(rx.match(s) for rx in HEADER_PREFIX_RES)
            or bool(re.search(r"Incomplete\s+data|No\s+data\s+submitted", s, re.I))
            or bool(re.search(r"\s\d{1,2}\.?\s+[A-Z]", s))
        )

        if is_suspicious:
            cleaned = extract_clean_name(ltype, prov, reg, s)
            if cleaned is None:
                delete_lgu_everywhere(conn, lgu_id)
                counts["deleted"] += 1
            else:
                res = merge_or_rename_lgu(conn, lgu_id, ltype, prov, cleaned)
                if res in ("merged", "renamed"):
                    counts[res] += 1
            continue

        # Clean grouped 2018/2021 opinion rows (multiple town names concatenated on one row,
        # e.g. 'San Isidro San Juan San Quintin Tayum' with zero financial_profiles rows)
        if ltype in ("city", "municipality") and len(s) > 28:
            fp_cnt = conn.execute("SELECT COUNT(*) FROM lgu_financial_profiles WHERE lgu_id=?", (lgu_id,)).fetchone()[0]
            hi_cnt = conn.execute("SELECT COUNT(*) FROM lgu_historical_line_items WHERE lgu_id=?", (lgu_id,)).fetchone()[0]
            if fp_cnt == 0 and hi_cnt == 0:
                if (
                    len(s.split()) >= 4
                    or " City " in s
                    or s.startswith("Modif")
                    or "Total " in s
                    or "Province " in s
                ):
                    delete_lgu_everywhere(conn, lgu_id)
                    counts["grouped_opinion_deleted"] += 1

    # Clean known stray truncated opinion tokens if any exist in lgus without fp rows
    orphans = [
        r[0]
        for r in conn.execute(
            """
            SELECT l.lgu_id FROM lgus l
            WHERE NOT EXISTS (SELECT 1 FROM lgu_financial_profiles fp WHERE fp.lgu_id = l.lgu_id)
              AND NOT EXISTS (SELECT 1 FROM barangay_financial_profiles bp WHERE bp.lgu_id = l.lgu_id)
              AND NOT EXISTS (SELECT 1 FROM lgu_historical_line_items hi WHERE hi.lgu_id = l.lgu_id)
              AND NOT EXISTS (SELECT 1 FROM lgu_audit_opinions ao WHERE ao.lgu_id = l.lgu_id)
            """
        )
    ]
    if orphans:
        ph = ",".join("?" * len(orphans))
        conn.execute(f"DELETE FROM lgu_aliases WHERE lgu_id IN ({ph})", orphans)
        conn.execute(f"DELETE FROM lgus WHERE lgu_id IN ({ph})", orphans)

    conn.commit()
    conn.close()
    print(f"Cleanup complete: {counts}, orphans_removed={len(orphans)}")


if __name__ == "__main__":
    main()

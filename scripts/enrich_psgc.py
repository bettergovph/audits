#!/usr/bin/env python3
"""
Enrich `lgus` table in SQLite with official PSA PSGC Q2 2024 metadata:
  - psgc_code (10-digit)
  - psgc_correspondence_code (9-digit)
  - income_class
  - city_class (HUC / ICC / CC for cities)
  - island_group (Luzon / Visayas / Mindanao)
  - pop_2015, pop_2020, pop_2024

Reads local PSA Q2 2024 snapshots from the directory specified by PSA_SNAPSHOT_DIR.
Writes match statistics and unmatched items to data/psgc_match_report.json.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_part3 as p3  # noqa: E402

PSA_SNAPSHOT_DIR = Path(
    os.environ.get(
        "PSA_SNAPSHOT_DIR",
        str(Path(__file__).resolve().parents[2] / "psa" / "data" / "classification" / "snapshots"),
    )
)
PROV_FILE = PSA_SNAPSHOT_DIR / "a503d7a269da706ec9f87b95b38e60b3e18185dbed3d594bba7b351bd84de8ea.json"
CITY_FILE = PSA_SNAPSHOT_DIR / "b5cf4a7401f77d204b1fac1b714a67dd9986c3b161a5dcb0a432c1044ceadb38.json"
MUN_FILE = PSA_SNAPSHOT_DIR / "675dd0cfffceeb2f5f22fce9fca66d2c578823d4d7542dbd420dd0b7ab0b2429.json"
INC_FILE = PSA_SNAPSHOT_DIR / "b1568d3766fa6aebc3252ef93d043ed904041cbe3587d72423a8e6b6d477480e.json"

PROV_SYNONYMS = {
    "compostela valley": "davao de oro",
    "north cotabato": "cotabato",
    "western samar": "samar",
    "samar western samar": "samar",
    "cotabato north cotabato": "cotabato",
    "saranggani": "sarangani",
    "sothern leyte": "southern leyte",
    "mindoro occ": "occidental mindoro",
    "negros occ": "negros occidental",
    "zamboanga norte": "zamboanga del norte",
    "zamboanga sur": "zamboanga del sur",
    "northern samar samar": "northern samar",
    "tawi tawi": "tawi tawi",
    "tawi -tawi": "tawi tawi",
    "nueva viscaya": "nueva vizcaya",
    "mt province": "mountain province",
}

CITY_SYNONYMS = {
    "trece martirez": "trece martires",
    "legaspi": "legazpi",
    "munoz": "science city of munoz",
    "city science of munoz": "science city of munoz",
    "science city of muno": "science city of munoz",
    "san jose del monte c": "san jose del monte",
    "san jose del monte cit": "san jose del monte",
    "ozamis": "ozamiz",
    "muntilupa": "muntinlupa",
    "meycauyan": "meycauayan",
    "samal": "island garden city of samal",
    "pegnan": "binan",
    "sto tomas": "santo tomas",
    "st tomas": "santo tomas",
    "tabacco": "tabaco",
    "guingoog": "gingoog",
    "valezuela": "valenzuela",
}

MUN_SYNONYMS = {
    "sta teresita": "santa teresita",
    "sto nino": "santo nino",
    "sto tomas": "santo tomas",
    "sto domingo": "santo domingo",
    "sta cruz": "santa cruz",
    "sta maria": "santa maria",
    "sta barbara": "santa barbara",
    "sta rosa": "santa rosa",
    "sta catalina": "santa catalina",
    "sta fe": "santa fe",
    "sta magdalena": "santa magdalena",
    "sta praexedes": "santa praxedes",
    "sta praxedes": "santa praxedes",
    "sta rita": "santa rita",
    "sta monica": "santa monica",
    "sta josefa": "santa josefa",
    "sta ignacia": "santa ignacia",
    "sta marcela": "santa marcela",
    "sta elena": "santa elena",
    "sta ana": "santa ana",
    "pinamungahan": "pinamungajan",
    "pozzorubio": "pozorrubio",
    "cordoba": "cordova",
    "datu saudi ampatuan": "datu saudi ampatuan",
    "gen mac arthur": "general macarthur",
    "gen macarthur": "general macarthur",
    "gen e aguinaldo": "general emilio aguinaldo",
    "gen m natividad": "general mamerto natividad",
    "g m natividad": "general mamerto natividad",
    "gen tinio": "general tinio",
    "ge tinio": "general tinio",
    "gen luna": "general luna",
    "gen mariano alvarez": "general mariano alvarez",
    "gen alvarez": "general mariano alvarez",
    "gen nakar": "general nakar",
    "gen salipada k pendatun": "gen s k pendatun",
    "general salipada k pendatun": "gen s k pendatun",
    "sultan sa barongis": "lambayong",
    "gov generoso": "governor generoso",
    "pres carlos p garcia": "president carlos p garcia",
    "pres quirino": "president quirino",
    "pres roxas": "president roxas",
    "pres manuel a roxas": "president manuel a roxas",
    "sen ninoy aquino": "senator ninoy aquino",
    "baay licuan": "licuan baay",
    "g del pilar": "gregorio del pilar",
    "angadanana": "angadanan",
    "a castaneda": "alfonso castaneda",
    "disalag": "dilasag",
    "d r trinidad": "dona remedios trinidad",
    "carrangalan": "carranglan",
    "talugtog": "talugtug",
    "zaragosa": "zaragoza",
    "capaz": "capas",
    "espanola": "sofronio espanola",
    "agdanganan": "agdangan",
    "burdeous": "burdeos",
    "macaleleon": "macalelon",
    "panulukan": "panukulan",
    "polilio": "polillo",
    "pililia": "pililla",
    "pio v corpuz": "pio v corpus",
    "castila": "castilla",
    "vincenzo sagun": "vincenzo a sagun",
    "roseller t lim": "roseller lim",
    "pigcawayan": "pigkawayan",
    "panamao": "old panamao",
    "datu montawal": "pagagawan",
    "ozamis": "ozamiz",
    "t boli": "tboli",
    "municipality of pateros": "pateros",
    "eb magalona": "enrique b magalona",
    "e b magalona": "enrique b magalona",
    "albuquerque": "alburquerque",
    "tangkal": "tangcal",
    "san policarpio": "san policarpo",
    "st bernard": "saint bernard",
    "calanugas": "calanogas",
    "silvino lubos": "silvino lobos",
    "aloquinsan": "aloguinsan",
    "buadipuso buntong": "buadiposo buntong",
    "s k pendatun": "gen s k pendatun",
    "sk pendatun": "gen s k pendatun",
    "s n dimaporo": "sultan naga dimaporo",
    "sn dimaporo": "sultan naga dimaporo",
    "panglima omar": "omar",
    "sumicip": "sumisip",
    "adjul": "hadji mohammad ajul",
    "h m ajul": "hadji mohammad ajul",
    "e villanueva": "enrique villanueva",
    "turtle island": "turtle islands",
    "datu blah sinsuat": "datu blah t sinsuat",
    "r magsaysay": "ramon magsaysay",
    "t a forner": "tobias fornier",
}


def fix_mojibake(s: str) -> str:
    """Fix double-encoded UTF-8 sequences like 'PiÃ±as' -> 'Piñas'."""
    if not s:
        return s
    if "Ã" in s:
        try:
            return s.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return s


def norm_key(s: str, strip_city: bool = False) -> str:
    s = fix_mojibake(s or "").strip()
    # Remove noisy table-header prefixes from 2002-2007 column wraps
    if len(s) > 40 and re.match(r"^(?:Internal|Allotment|Collections)\b", s, re.I):
        m = re.search(r".*\b(?:Income|Allotment)\s+([A-Z][A-Za-z\.\-\s]+)$", s)
        if m:
            s = m.group(1)
    s = p3.strip_accents(s).lower()
    s = s.replace("&", " and ")
    s = re.sub(r"\(.*?\)", " ", s)  # remove parenthetical notes like (Capital) or (old name)
    if strip_city:
        s = re.sub(r"^(?:island garden city of|science city of|islamic city of|city of)\s+", "", s)
        s = re.sub(r"\s+city$", "", s)
    # Abbreviations
    s = re.sub(r"\bsta\.?\s+", "santa ", s)
    s = re.sub(r"\bsto\.?\s+", "santo ", s)
    s = re.sub(r"\bgov\.?\s+", "governor ", s)
    s = re.sub(r"\bgen\.?\s+", "general ", s)
    s = re.sub(r"\bpres\.?\s+", "president ", s)
    s = re.sub(r"\bsen\.?\s+", "senator ", s)
    s = re.sub(r"\bmt\.?\s+", "mountain ", s)
    s = re.sub(r"\bdr\.?\s+", "dr ", s)
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def compact_key(s: str) -> str:
    return s.replace(" ", "")


def parse_pops(rec: dict) -> Tuple[Optional[int], Optional[int], Optional[int]]:
    p15 = p20 = p24 = None
    for p in rec.get("populations", []) or []:
        yr = p.get("year")
        raw = str(p.get("population", "")).replace(",", "").strip()
        val = int(raw) if raw.isdigit() else None
        if yr == 2015:
            p15 = val
        elif yr == 2020:
            p20 = val
        elif yr == 2024:
            p24 = val
    return p15, p20, p24


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich lgus table with PSA PSGC Q2 2024 metadata")
    parser.add_argument("--db", default="data/lgu_financials.sqlite")
    parser.add_argument("--out", default="data/psgc_match_report.json")
    args = parser.parse_args()

    prov_recs = [r for r in json.loads(PROV_FILE.read_text())["records"] if r.get("geographic_level") == "Prov"]
    city_recs = [r for r in json.loads(CITY_FILE.read_text())["records"] if r.get("geographic_level") == "City"]
    mun_recs = [r for r in json.loads(MUN_FILE.read_text())["records"] if r.get("geographic_level") == "Mun"]
    inc_recs = json.loads(INC_FILE.read_text())["records"]
    inc_by_code = {r["code"]: (r.get("income_classification") or "").strip() for r in inc_recs}

    # Lookup helpers
    prv_to_prov_norm: Dict[int, str] = {}
    prov_by_key: Dict[str, dict] = {}
    for r in prov_recs:
        pk = norm_key(r["area_name"])
        prv_to_prov_norm[r["prv"]] = pk
        prov_by_key[pk] = r
        prov_by_key[compact_key(pk)] = r
        if r.get("old_name"):
            ok = norm_key(r["old_name"])
            prov_by_key.setdefault(ok, r)

    # Cities
    city_by_prov_name: Dict[Tuple[str, str], dict] = {}
    city_by_name_only: Dict[str, List[dict]] = {}
    for r in city_recs:
        pnorm = prv_to_prov_norm.get(r["prv"], "")
        ck_full = norm_key(r["area_name"], strip_city=False)
        ck_strip = norm_key(r["area_name"], strip_city=True)
        for ck in {ck_full, ck_strip, compact_key(ck_strip)}:
            if not ck:
                continue
            city_by_prov_name[(pnorm, ck)] = r
            city_by_name_only.setdefault(ck, []).append(r)
        if r.get("old_name"):
            ok = norm_key(r["old_name"], strip_city=True)
            if ok:
                city_by_prov_name[(pnorm, ok)] = r
                city_by_name_only.setdefault(ok, []).append(r)

    # Region mapping from PSA `reg` integer to historical/canonical COA region codes
    REG_INT_TO_CODES = {
        1: {"R01"},
        2: {"R02"},
        3: {"R03"},
        4: {"R04", "R04A"},
        5: {"R05"},
        6: {"R06", "NIR"},
        7: {"R07", "NIR"},
        8: {"R08"},
        9: {"R09"},
        10: {"R10"},
        11: {"R11"},
        12: {"R12"},
        13: {"NCR"},
        14: {"CAR"},
        15: {"ARMM", "BARMM"},
        16: {"R13"},
        17: {"R04", "R04B"},
        18: {"NIR", "R06", "R07"},
        19: {"ARMM", "BARMM"},
    }

    # Municipalities
    mun_by_prov_name: Dict[Tuple[str, str], dict] = {}
    mun_by_name_only: Dict[str, List[dict]] = {}
    for r in mun_recs:
        pnorm = prv_to_prov_norm.get(r["prv"], "")
        if r.get("reg") == 13 and r.get("prv") == 806:
            # Skip Manila SubMun districts (Tondo, Binondo, etc.)
            continue
        mk = norm_key(r["area_name"], strip_city=True)
        for cand in {mk, compact_key(mk)}:
            if not cand:
                continue
            mun_by_prov_name[(pnorm, cand)] = r
            mun_by_name_only.setdefault(cand, []).append(r)
        if r.get("old_name"):
            ok = norm_key(r["old_name"], strip_city=True)
            if ok:
                mun_by_prov_name[(pnorm, ok)] = r
                mun_by_name_only.setdefault(ok, []).append(r)

    def resolve_prov_norm(p: str) -> str:
        k = norm_key(p)
        return PROV_SYNONYMS.get(k, k)

    def match_city(canon: str, prov: str, reg_code: str) -> Optional[dict]:
        ck = norm_key(canon, strip_city=True)
        ck = CITY_SYNONYMS.get(ck, ck)
        pnorm = resolve_prov_norm(prov)
        # 1. Exact (prov, name)
        if pnorm:
            for p_cand in (pnorm, "maguindanao del norte" if pnorm == "maguindanao" else "", "maguindanao del sur" if pnorm == "maguindanao" else ""):
                if not p_cand:
                    continue
                if (p_cand, ck) in city_by_prov_name:
                    return city_by_prov_name[(p_cand, ck)]
                if (p_cand, compact_key(ck)) in city_by_prov_name:
                    return city_by_prov_name[(p_cand, compact_key(ck))]
        # 2. Unique city name (or HUCs whose PSA prv isn't the geographic province)
        cands = city_by_name_only.get(ck) or city_by_name_only.get(compact_key(ck)) or []
        if len(cands) == 1:
            return cands[0]
        # Filter by region
        reg_cands = [c for c in cands if reg_code in REG_INT_TO_CODES.get(c.get("reg", -1), set())]
        if len(reg_cands) == 1:
            return reg_cands[0]
        # Special case: Cotabato City / Isabela City
        if ck == "cotabato" and cands:
            return cands[0]
        if ck == "isabela" and cands:
            return cands[0]
        # Special case: Pateros (NCR municipality stored under city in Excerpts)
        if ck in ("pateros", "municipality of pateros") and "pateros" in mun_by_name_only:
            return mun_by_name_only["pateros"][0]
        return None

    def match_mun(canon: str, prov: str, reg_code: str) -> Optional[dict]:
        mk = norm_key(canon, strip_city=True)
        mk = MUN_SYNONYMS.get(mk, mk)
        pnorm = resolve_prov_norm(prov)
        if mk == "tagoloan" and pnorm == "lanao del sur":
            mk = "tagoloan ii"
        prov_cands = [pnorm]
        if pnorm == "maguindanao":
            prov_cands.extend(["maguindanao del norte", "maguindanao del sur"])
        elif pnorm == "cotabato":
            prov_cands.append("cotabato")
        # 1. Match inside province
        for pc in prov_cands:
            if not pc:
                continue
            for m_try in (mk, compact_key(mk)):
                if (pc, m_try) in mun_by_prov_name:
                    return mun_by_prov_name[(pc, m_try)]
                # Some historical municipalities became cities later (Calaca, Carmona, Baliwag, etc.)
                if (pc, m_try) in city_by_prov_name:
                    return city_by_prov_name[(pc, m_try)]
        # 2. If province was empty (e.g. 2002-2007), try unique name or region match
        if not pnorm:
            cands = mun_by_name_only.get(mk) or mun_by_name_only.get(compact_key(mk)) or []
            if len(cands) == 1:
                return cands[0]
            reg_cands = [c for c in cands if reg_code in REG_INT_TO_CODES.get(c.get("reg", -1), set())]
            if len(reg_cands) == 1:
                return reg_cands[0]
            if not cands:
                return match_city(canon, "", reg_code)
        else:
            # 3. Handle municipalities transferred between provinces historically (e.g. Cotabato -> SGA BARMM, Davao del Sur -> Davao Occidental, Compostela Valley -> Davao de Oro)
            cands = mun_by_name_only.get(mk) or mun_by_name_only.get(compact_key(mk)) or []
            if len(cands) == 1:
                return cands[0]
            # Filter by same region or neighboring split province
            reg_cands = [c for c in cands if reg_code in REG_INT_TO_CODES.get(c.get("reg", -1), set())]
            if len(reg_cands) == 1:
                return reg_cands[0]
            # Davao Occidental split from Davao del Sur; Maguindanao -> BARMM SGA (code prefix 19999...)
            if pnorm == "davao del sur":
                for c in cands:
                    if prv_to_prov_norm.get(c["prv"]) == "davao occidental":
                        return c
            if pnorm == "cotabato":
                for c in cands:
                    if c.get("reg") in (12, 19):
                        return c
            # If promoted to city without matching prov_norm (e.g. Pateros or HUC edge)
            if not cands:
                c_hit = match_city(canon, prov, reg_code)
                if c_hit:
                    return c_hit
        return None

    conn = sqlite3.connect(args.db)
    conn.row_factory = sqlite3.Row

    # First reclassify / merge non-LGU component units mistakenly typed as city in 2009-2012
    for cu_name in ("Pamantasan Ng Lungsod Ng Maynila", "Quezon City General Hospital"):
        city_row = conn.execute(
            "SELECT lgu_id, current_region_code FROM lgus WHERE lgu_type='city' AND canonical_name=?",
            (cu_name,),
        ).fetchone()
        if not city_row:
            continue
        old_id = city_row[0]
        cu_row = conn.execute(
            "SELECT lgu_id FROM lgus WHERE lgu_type='component_unit' AND canonical_name=?",
            (cu_name,),
        ).fetchone()
        if cu_row:
            new_id = cu_row[0]
            for tbl in ("lgu_financial_profiles", "lgu_historical_line_items", "lgu_audit_opinions"):
                conn.execute(f"UPDATE OR IGNORE {tbl} SET lgu_id=?, lgu_type='component_unit' WHERE lgu_id=?", (new_id, old_id)) if tbl != "lgu_historical_line_items" else conn.execute(f"UPDATE OR IGNORE {tbl} SET lgu_id=? WHERE lgu_id=?", (new_id, old_id))
                conn.execute(f"DELETE FROM {tbl} WHERE lgu_id=?", (old_id,))
            conn.execute("UPDATE OR IGNORE lgu_aliases SET lgu_id=?, lgu_type='component_unit' WHERE lgu_id=?", (new_id, old_id))
            conn.execute("DELETE FROM lgu_aliases WHERE lgu_id=?", (old_id,))
            conn.execute("DELETE FROM lgus WHERE lgu_id=?", (old_id,))
        else:
            conn.execute("UPDATE lgus SET lgu_type='component_unit' WHERE lgu_id=?", (old_id,))
            conn.execute("UPDATE lgu_financial_profiles SET lgu_type='component_unit' WHERE lgu_id=?", (old_id,))
            conn.execute("UPDATE lgu_audit_opinions SET lgu_type='component_unit' WHERE lgu_id=?", (old_id,))

    rows = conn.execute("SELECT lgu_id, lgu_type, province_name, canonical_name, current_region_code FROM lgus").fetchall()

    matched_psgc_codes: Dict[str, set] = {"province": set(), "city": set(), "municipality": set()}
    stats = {
        "province": {"total_db": 0, "matched_db": 0},
        "city": {"total_db": 0, "matched_db": 0},
        "municipality": {"total_db": 0, "matched_db": 0},
    }
    unmatched: Dict[str, List[dict]] = {"province": [], "city": [], "municipality": []}

    updates: List[tuple] = []
    for r in rows:
        ltype = r["lgu_type"]
        if ltype not in stats:
            continue
        stats[ltype]["total_db"] += 1
        rec = None
        if ltype == "province":
            pk = resolve_prov_norm(r["canonical_name"])
            rec = prov_by_key.get(pk) or prov_by_key.get(compact_key(pk))
        elif ltype == "city":
            rec = match_city(r["canonical_name"], r["province_name"], r["current_region_code"])
        elif ltype == "municipality":
            rec = match_mun(r["canonical_name"], r["province_name"], r["current_region_code"])

        if rec is not None:
            stats[ltype]["matched_db"] += 1
            matched_psgc_codes[ltype].add(rec["code"])
            p15, p20, p24 = parse_pops(rec)
            inc_cls = (rec.get("income_classification") or inc_by_code.get(rec["code"]) or "").strip() or None
            c_cls = (rec.get("city_class") or "").strip() or None
            isl = (rec.get("island_region") or "").strip() or None
            updates.append((
                rec["code"],
                rec.get("correspondence_code") or None,
                inc_cls,
                c_cls,
                isl,
                p15,
                p20,
                p24,
                r["lgu_id"],
            ))
        else:
            unmatched[ltype].append({
                "lgu_id": r["lgu_id"],
                "name": r["canonical_name"],
                "province": r["province_name"],
                "region": r["current_region_code"],
            })

    conn.executemany(
        """
        UPDATE lgus SET
            psgc_code = ?,
            psgc_correspondence_code = ?,
            income_class = ?,
            city_class = ?,
            island_group = ?,
            pop_2015 = ?,
            pop_2020 = ?,
            pop_2024 = ?
        WHERE lgu_id = ?
        """,
        updates,
    )
    conn.commit()

    # Check active 2024/2025 coverage
    missing_psa_provs = [r["area_name"] for r in prov_recs if r["code"] not in matched_psgc_codes["province"]]
    missing_psa_cities = [r["area_name"] for r in city_recs if r["code"] not in matched_psgc_codes["city"]]
    real_muns_psa = [r for r in mun_recs if not (r.get("reg") == 13 and r.get("prv") == 806) and r["code"] != "0990101000"]
    matched_active_muns = sum(
        1 for r in real_muns_psa
        if r["code"] in matched_psgc_codes["municipality"] or r["code"] in matched_psgc_codes["city"]
    )

    # Check FY 2024/2025 database rows match rate
    recent_rates = {}
    for ltype in ("province", "city", "municipality"):
        tot_24 = conn.execute(
            """
            SELECT COUNT(DISTINCT fp.lgu_id), COUNT(DISTINCT CASE WHEN l.psgc_code IS NOT NULL THEN fp.lgu_id END)
            FROM lgu_financial_profiles fp JOIN lgus l ON l.lgu_id = fp.lgu_id
            WHERE fp.fiscal_year >= 2022 AND l.lgu_type = ?
            """,
            (ltype,),
        ).fetchone()
        recent_rates[ltype] = {"distinct_2022_2025": tot_24[0], "matched_psgc": tot_24[1]}

    conn.close()

    report = {
        "psa_active_coverage": {
            "provinces_total": len(prov_recs),
            "provinces_matched": len(prov_recs) - len(missing_psa_provs),
            "missing_provinces": missing_psa_provs,
            "cities_total": len(city_recs),
            "cities_matched": len(city_recs) - len(missing_psa_cities),
            "missing_cities": missing_psa_cities,
            "municipalities_psa_total": len(real_muns_psa),
            "municipalities_psa_matched": matched_active_muns,
        },
        "db_lgus_stats": stats,
        "recent_2022_2025_coverage": recent_rates,
        "unmatched_counts": {k: len(v) for k, v in unmatched.items()},
        "unmatched_samples": {k: v[:40] for k, v in unmatched.items()},
    }
    Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({
        "psa_active_coverage": report["psa_active_coverage"],
        "db_lgus_stats": report["db_lgus_stats"],
        "recent_2022_2025_coverage": report["recent_2022_2025_coverage"],
    }, indent=2))


if __name__ == "__main__":
    main()

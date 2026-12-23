#!/usr/bin/env python3
"""
Parse PART I (Consolidated Summary of Audit Opinions Rendered on the Fairness of
Presentation of the Financial Statements) from COA LGU AFR Volume II PDFs for
CY 2018 through CY 2025.

Populates `lgu_audit_opinions` (replacing 2018-2025 rows idempotently while preserving
2008-2010 and 2012 excerpt opinions).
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
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_part3 as p3  # noqa: E402

YEARS = list(range(2017, 2026))

BULLET_RE = re.compile(r"^(?:[•\uf0b7\uf0a7\uf0a8]|-\s+)")
AMOUNT_RE = re.compile(
    r"(?:₱|PhP|Php|P)\s*([0-9][0-9,]*(?:\.[0-9]+)?)\s*(trillion|billion|million|thousand)?\b",
    re.I,
)
MULT_MAP = {
    "trillion": 1e12,
    "billion": 1e9,
    "million": 1e6,
    "thousand": 1e3,
}

CATEGORY_RULES: List[Tuple[str, Tuple[str, ...]]] = [
    ("Non-Submission of FS", (
        "non-submission", "non submission", "failure to submit", "did not submit",
        "not submitted", "no financial statement", "unsubmitted", "late submission",
        "no fs", "non-preparation of financial statements",
    )),
    ("PPE & Land", (
        "property, plant", "property plant", "ppe", "rpcppe", "semi-expendable",
        "construction-in-progress", "construction in progress", "infrastructure asset",
        "depreciation", "transfer certificate", "tct", "unserviceable propert",
        "biological asset", "investment property", "land account", "public infrastructure",
        "road network",
    )),
    ("Cash & Bank", (
        "cash in bank", "cib", "bank reconciliation", "brs", "cash in vault",
        "petty cash", "cashbook", "cash - local treasury", "cash–local treasury",
        "cash – local treasury", "cash local treasury", "cash accounts",
        "reconciling item", "staled check", "stale check",
    )),
    ("Advances & Liquidations", (
        "cash advance", "advances to officers", "advances for operating",
        "advances for payroll", "advances to special disbursing", "unliquidated",
        "intelligence fund", "confidential fund",
    )),
    ("Inventories & Supplies", (
        "inventory", "inventories", "supplies", "welfare goods", "drugs and medicines",
        "stock card", "supplies ledger", "rpci", "ssmi",
    )),
    ("Receivables & Taxes", (
        "receivable", "rpt", "set ", "special education tax", "real property tax",
        "disallowance", "due from ngas", "due from lgus", "due from ngos",
        "other receivables", "loans receivable", "taxpayers",
    )),
    ("Payables & Inter-Fund", (
        "payable", "due to ", "reciprocal", "due from other funds", "due to other funds",
        "liabilities", "loans payable", "gsis", "philhealth", "pag-ibig", "hdmf", "bir",
        "withholding tax", "accounts payable", "inter-agency",
    )),
    ("Disbursements & Docs", (
        "disbursement voucher", "dvs", " dv ", "unsupported", "lacking document",
        "supporting document", "journal entry voucher", "jev", "liquidated",
        "paid without", "vouchers",
    )),
    ("Trust & Special Funds", (
        "trust fund", "ldrrmf", "bdrrmf", "drrm", "20% development fund", "20% df",
        "special education fund", "sef", "gad", "gender and development",
        "calamity fund", "quick response fund",
    )),
    ("Procurement & Projects", (
        "procurement", "bidding", "ra 9184", "r.a. 9184", "contractor",
        "liquidated damages", "unimplemented", "infrastructure project", "contract",
        "retention money",
    )),
]


def extract_max_amount_php(text: str) -> Optional[float]:
    best: Optional[float] = None
    for m in AMOUNT_RE.finditer(text):
        num_str = m.group(1).replace(",", "")
        try:
            val = float(num_str)
        except ValueError:
            continue
        mult_key = (m.group(2) or "").lower()
        if mult_key in MULT_MAP:
            val *= MULT_MAP[mult_key]
        if best is None or val > best:
            best = val
    return round(best, 2) if best is not None else None


def categorize_finding(text: str) -> str:
    low = f" {text.lower()} "
    for cat, keywords in CATEGORY_RULES:
        if any(kw in low for kw in keywords):
            return cat
    return "Financial Reporting & Other"


def clean_finding_text(lines: List[str]) -> str:
    joined = " ".join(lines)
    # Strip trailing "; and" / ";" / extra whitespace while preserving terminal period if helpful
    joined = re.sub(r"\s+", " ", joined).strip()
    joined = re.sub(r"^(?:[•\uf0b7\uf0a7\uf0a8]|-\s+)\s*", "", joined).strip()
    joined = re.sub(r"[;,\s]+and\s*$", "", joined, flags=re.I).strip()
    if joined.endswith(";"):
        joined = joined[:-1].strip() + "."
    return joined


def extract_structured_findings(reason_lines: List[Tuple[int, str]], audit_opinion: str) -> List[dict]:
    if not reason_lines:
        return []
    # Filter header/footer artifacts
    cleaned_lines: List[Tuple[int, str]] = []
    for pg, txt in reason_lines:
        s = re.sub(r"\s+", " ", txt).strip()
        if not s:
            continue
        u = s.upper()
        if (
            re.match(r"^\d{1,3}$", s)
            or "TABLE OF CONTENTS" in u
            or "REASONS FOR OPINION" in u
            or "CONSOLIDATED SUMMARY OF AUDIT" in u
            or u in ("OPINION", "AUDIT OPINION", "LGU", "PROVINCES", "CITIES", "MUNICIPALITIES")
        ):
            continue
        cleaned_lines.append((pg, s))

    if not cleaned_lines:
        return []

    groups: List[Tuple[int, List[str]]] = []
    cur_pg = cleaned_lines[0][0]
    cur_buf: List[str] = []

    for pg, s in cleaned_lines:
        is_bullet = bool(BULLET_RE.match(s))
        if is_bullet:
            if cur_buf:
                groups.append((cur_pg, cur_buf))
            cur_pg = pg
            cur_buf = [s]
        else:
            if not cur_buf:
                cur_pg = pg
            cur_buf.append(s)

    if cur_buf:
        groups.append((cur_pg, cur_buf))

    findings: List[dict] = []
    for pg, buf in groups:
        text = clean_finding_text(buf)
        if not text:
            continue
        if len(text) < 12 and not any(k in text.lower() for k in ("no fs", "non-submission", "unsubmitted", "not submitted")):
            continue
        findings.append({
            "finding_order": len(findings) + 1,
            "category": categorize_finding(text),
            "finding_text": text,
            "amount_mentioned_php": extract_max_amount_php(text),
            "source_page": pg,
        })

    if audit_opinion == "Unmodified" and not findings:
        return []
    return findings

# COA prints a few opinions misspelled ('Qualfied', 'Qualifie', 'Quaified', 'Unqulified', 'Unqualifie').
# They are matched here and normalized below; `raw_opinion` keeps the printed spelling.
UNQUALIFIED = r"Unqu(?:ali?fied?|lified)"
QUALIFIED = r"Qua(?:li?fied?|ified)"
CITY_HEADER = r"(?:City|Citiy|Cities)"
MUNICIPALITY_HEADER = r"Municipalit(?:y|ies|es)"

OPINION_RE = re.compile(
    rf"^({UNQUALIFIED}(?:\s*/\s*Unmodified|\s*/)?|"
    r"Unmodified(?:\s*/\s*Qualified|\s*/)?|"
    rf"{QUALIFIED}(?:\s*/\s*Modified|\s*/)?|"
    r"Modified(?:\s*/\s*Qualified|\s*/)?|"
    r"Adverse(?:\s+Opinion)?|"
    r"Disclaimer(?:\s+of(?:\s+Opinion)?)?|"
    r"No\s+Opinion|"
    r"Not\s+Audited|"
    r"Not\s+Submitted|"
    r"Management(?:\s+Letter)?)$",
    re.I,
)

COMP_UNIT_KEYWORDS = (
    "HOSPITAL", "MEDICAL CENTER", "SANITARIUM", "INFIRMARY",
    "UNIVERSITY", "COLLEGE", "PAMANTASAN", "POLYTECHNIC", "INSTITUTE",
    "WATER DISTRICT", "WATERWORKS", "ECONOMIC ENTERPRISE", "MARKET",
    "SLAUGHTERHOUSE", "TERMINAL", "DEVELOP", "AUTHORITY", "CORPORATION",
    "FOUNDATION", "COMPLEX", "PORT", "CENTER", "SCHOOL", "ACADEMY",
    "HOME FOR", "CEMETERY", "MUSEUM", "LIBRARY", "LGU HOSPITAL",
)

PROVINCE_ALIASES_VOL2 = {
    "maguindanao del norte": "Maguindanao del Norte",
    "maguindanao del sur": "Maguindanao del Sur",
    "shariff kabunsuan": "Shariff Kabunsuan",
    "cotabato north": "Cotabato",
    "north cotabato": "Cotabato",
    "compostela valley": "Davao de Oro",
    "davao de oro": "Davao de Oro",
    "western samar": "Samar",
    "samar (western samar)": "Samar",
    "mindoro occidental": "Occidental Mindoro",
    "mindoro oriental": "Oriental Mindoro",
    "tawi tawi": "Tawi-Tawi",
    "tawi-tawi": "Tawi-Tawi",
    "mt. province": "Mountain Province",
    "mt province": "Mountain Province",
}


def detect_vol2_region(line: str) -> Optional[str]:
    """Strict region header detection for Volume II Part I."""
    s = p3.normalize_space(line)
    if not s or len(s) > 80 or s[0].islower():
        return None
    u = s.upper()
    if any(b in u for b in (
        "QUALIFIED", "UNMODIFIED", "MANAGEMENT", "MILLION", "BILLION", "PESOS",
        "AUDIT", "ACCOUNT", "FINANCIAL", "DUE TO", "TOTALING", "AMOUNTING", "WHICH", "WERE",
    )):
        return None
    if re.match(r"^\d+\.\s", s):
        return None
    if s.startswith(("•", "\uf0b7", "-", "*", "(")):
        return None

    # Special Volume II headers
    if u.startswith(("RSAO", "NEGROS ISLAND")) or re.match(r"^(?:REGION\s+)?(?:XVI|XVIII|NIR)\b", u):
        return "NIR"
    if u.startswith(("BANGSAMORO AUTONOMOUS", "BARMM")):
        return "BARMM"
    if u.startswith(("AUTONOMOUS REGION IN MUSLIM", "ARMM")):
        return "ARMM"
    if u.startswith("NATIONAL CAPITAL REGION") or u in ("NCR", "NATIONAL CAPITAL REGION (NCR)"):
        return "NCR"
    if u.startswith("CORDILLERA ADMINISTRATIVE REGION") or u in ("CAR", "CORDILLERA ADMINISTRATIVE REGION (CAR)"):
        return "CAR"
    if re.match(r"^(?:REGION\s+XIII\b|XIII\s*[–\-]|CARAGA\b)", u):
        return "R13"

    # Reject prose unless explicitly starts with REGION or Roman numeral + separator
    if re.match(r"^(?:REGION\s+[IVX]+(?:-[AB])?|[IVX]+(?:-[AB])?\s*[–\-])", u):
        code = p3.normalize_region_header(s)
        if code:
            return code
    return None


def norm_prov_vol2(raw: str) -> Optional[str]:
    """Return canonical province name if `raw` matches a Philippine province."""
    s = p3.normalize_space(raw).rstrip(":").strip()
    s = re.sub(r"^(?:PROVINCE\s+OF|PROVINCIAL\s+GOVERNMENT\s+OF)\s+", "", s, flags=re.I).strip()
    s = re.sub(r"^(?:Municipalities\s+(?:of|in)\s+)", "", s, flags=re.I).strip()
    if not s or len(s) > 45:
        return None
    low = p3.strip_accents(s).lower()
    if low in PROVINCE_ALIASES_VOL2:
        return PROVINCE_ALIASES_VOL2[low]
    cand = p3.normalize_province_name(s)
    if cand in p3.PROVINCE_CURRENT_REGION:
        return cand
    return None


def normalize_opinion_label(raw_op: str) -> Tuple[str, str]:
    raw_clean = re.sub(r"\s+", " ", raw_op).strip(" /")
    low = raw_clean.lower()
    if re.match(UNQUALIFIED, raw_clean, re.I) or "unmodified" in low:
        return "Unmodified", raw_clean
    if "adverse" in low:
        return "Adverse", raw_clean
    if "disclaimer" in low:
        return "Disclaimer", raw_clean
    if re.match(QUALIFIED, raw_clean, re.I) or "modified" in low:
        return "Qualified", raw_clean
    if "no opinion" in low or "management" in low or "not audited" in low or "not submitted" in low:
        return "Not Audited", raw_clean
    return "Not Audited", raw_clean


def join_wrapped_rows(flat_lines: List[Tuple[int, int, str]]) -> List[Tuple[int, int, str]]:
    """Join rows where both the LGU name and the opinion wrap onto a second line:

        Province of   Qualified/          Province of Benguet   Qualified/
        Benguet       Modified       ->                         Modified

    Left as they are, they would be read as two LGUs ('Province of' and 'Benguet').
    """
    out = list(flat_lines)
    for i in range(len(out) - 1):
        (pg_a, col_a, ln_a), (pg_b, col_b, ln_b) = out[i], out[i + 1]
        a, b = re.split(r"\s{2,}", ln_a.strip()), re.split(r"\s{2,}", ln_b.strip())
        if (
            pg_a != pg_b
            or len(a) < 2
            or len(b) < 2
            or not OPINION_RE.match(a[1])
            or not a[1].endswith("/")
            or not re.match(rf"^(?:Modified|Unmodified|{QUALIFIED})$", b[1], re.I)
            or OPINION_RE.match(b[0])
        ):
            continue
        pos_a, pos_b = ln_a.find(a[1], len(a[0])), ln_b.find(b[1], len(b[0]))
        name = f"{ln_a[:pos_a].rstrip()} {b[0]}"
        shift = max(0, len(name) + 2 - pos_a)
        out[i] = (pg_a, col_a + shift, name.ljust(pos_a + shift) + ln_a[pos_a:])
        out[i + 1] = (pg_b, col_b + shift, " " * (pos_b + shift) + ln_b[pos_b:])
    return out


def extract_part1_text(pdf_path: Path) -> Tuple[List[str], int]:
    """Run pdftotext -layout on pages 4..700 and slice up to PART II."""
    out = subprocess.run(
        ["pdftotext", "-f", "4", "-l", "700", "-layout", str(pdf_path), "-"],
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8", errors="replace")
    pages = out.split("\x0c")
    kept_pages: List[str] = []
    for pg in pages:
        if re.search(r"(?m)^\s*PART\s+II\b", pg):
            # Ensure it's the PART II divider/start and not TOC
            if "TABLE OF CONTENTS" not in pg.upper():
                break
        kept_pages.append(pg)
    return kept_pages, 4


def parse_year_opinions(zip_path: Path, fy: int) -> List[dict]:
    member = f"COA_LGU_AFR/{fy}_Volume_II.pdf"
    with zipfile.ZipFile(zip_path) as z:
        pdf_bytes = z.read(member)

    with tempfile.NamedTemporaryFile(suffix=".pdf") as tf:
        tf.write(pdf_bytes)
        tf.flush()
        pages, p_offset = extract_part1_text(Path(tf.name))

    records: List[dict] = []
    current_region = "NCR"
    current_tier: Optional[str] = None
    current_province = ""
    has_explicit_provinces_header = False

    pending_lgu_lines: List[str] = []
    last_record: Optional[dict] = None
    last_op_col: int = 24
    seen_provinces: set = set()

    # Flatten pages into (page_num, page_reason_col, raw_ln) for column-aware opinion + reasons parsing
    flat_lines: List[Tuple[int, int, str]] = []
    for idx, pg_text in enumerate(pages):
        page_num = p_offset + idx
        if "TABLE OF CONTENTS" in pg_text.upper() or re.match(r"^\s*PART\s+I\s*$", pg_text.strip()):
            continue
        reas_hdr = 48
        op_hdr_end = 36
        bullet_cols: List[int] = []
        pg_lines = pg_text.splitlines()
        for raw_ln in pg_lines:
            ri = raw_ln.find("Reasons")
            if ri >= 20:
                reas_hdr = ri
            oi = raw_ln.upper().find("OPINION")
            if oi >= 10:
                op_hdr_end = max(op_hdr_end, oi + len("OPINION"))
            m_b = re.search(r"[•\uf0b7\uf0a7\uf0a8]", raw_ln)
            if m_b and m_b.start() >= 18:
                bullet_cols.append(m_b.start())

        if bullet_cols:
            min_b = min(bullet_cols)
            if 18 <= min_b <= max(reas_hdr + 8, 60):
                page_reason_col = min_b
            else:
                page_reason_col = max(24, min(reas_hdr, 52))
        else:
            page_reason_col = max(24, min(reas_hdr, op_hdr_end + 2, 52))

        for raw_ln in pg_lines:
            if raw_ln.strip():
                flat_lines.append((page_num, page_reason_col, raw_ln))

    flat_lines = join_wrapped_rows(flat_lines)

    def is_followed_by_tier_header(start_i: int, province: str) -> bool:
        for k in range(start_i + 1, min(len(flat_lines), start_i + 600)):
            _, rc, ln_k = flat_lines[k]
            ind_k = len(ln_k) - len(ln_k.lstrip(" "))
            if ind_k >= 15:
                continue
            sk = p3.normalize_space(ln_k[:rc])
            if re.match(rf"^(?:{CITY_HEADER}|{MUNICIPALITY_HEADER})\s*:?$", sk, re.I):
                return True
            if detect_vol2_region(p3.normalize_space(ln_k)):
                return False
            # Another LGU row with an opinion means this wasn't a Province heading, unless it is one of
            # the province's own units (e.g. 'La Union Medical Center' right under 'La Union')
            rp = re.split(r"\s{2,}", ln_k.strip())
            if len(rp) >= 2 and OPINION_RE.match(rp[1]) and not rp[0].upper().startswith(province.upper()):
                return False
        return False

    for li, (page_num, reas_col, raw_ln) in enumerate(flat_lines):
        indent = len(raw_ln) - len(raw_ln.lstrip(" "))
        s = p3.normalize_space(raw_ln)

        # Skip page numbers & column headers
        if re.match(r"^\d{1,3}$", s):
            continue
        u = s.upper()
        if (
            "CONSOLIDATED SUMMARY OF AUDIT OPINIONS" in u
            or "RENDERED ON THE FAIRNESS OF PRESENTATION" in u
            or re.match(r"^CALENDAR YEAR \d{4}$", u)
            or u.startswith("LGU AUDIT OPINION")
            or u.startswith("LGU REASONS FOR")
            or u in ("LGU", "LGU AUDIT", "AUDIT", "OPINION", "AUDIT OPINION")
            or u.startswith("REASONS FOR OPINION")
        ):
            continue

        # Region header detection MUST happen before indent filtering (centered headers have indent > 15)
        reg_hit = detect_vol2_region(s)
        if reg_hit:
            current_region = reg_hit
            current_tier = None
            current_province = ""
            has_explicit_provinces_header = False
            pending_lgu_lines.clear()
            last_record = None
            continue

        # Second line of a wrapped opinion ("Qualified/" + "Modified"). In narrow layouts it sits left of
        # column 15, so without this it would be read as the start of the next LGU's name.
        is_wrapped_opinion = (
            last_record is not None
            and indent >= max(6, last_op_col - 4)
            and re.match(r"^(?:/\s*)?(?:Modified|Unmodified|Qualified|of\s+Opinion|Opinion|Letter)(?:\s{2,}|$)", raw_ln.strip())
        )

        # Indented continuation lines in opinion column and/or right-side Reasons column
        if indent >= 15 or is_wrapped_opinion:
            if last_record is not None:
                col_cut = max(
                    15,
                    (min(last_record["reason_col"], reas_col) - 2)
                    if page_num == last_record["source_page"]
                    else (reas_col - 2),
                )
                mid_start = max(0, last_op_col - 4)
                mid_slice = raw_ln[mid_start:col_cut + 2].strip()
                if mid_slice in ("Modified", "Unmodified", "Qualified", "Letter", "of Opinion", "Opinion"):
                    comb = f"{last_record['raw_opinion']} {mid_slice}".strip()
                    last_record["audit_opinion"], last_record["raw_opinion"] = normalize_opinion_label(comb)
                    token_pos = raw_ln.find(mid_slice, mid_start)
                    tail = raw_ln[token_pos + len(mid_slice):].strip()
                else:
                    tail = raw_ln[col_cut:].strip()
                    if not tail and indent >= max(col_cut - 4, 22):
                        tail = raw_ln.strip()
                if tail:
                    last_record["reason_lines"].append((page_num, tail))
            continue

        # Parse LGU cell + Opinion cell WITHOUT collapsing multi-space column separators
        raw_stripped = raw_ln.strip()
        raw_parts = re.split(r"\s{2,}", raw_stripped)
        if len(raw_parts) >= 2 and re.match(r"^\d+\.?$", raw_parts[0]):
            raw_parts = [f"{raw_parts[0]} {raw_parts[1]}"] + raw_parts[2:]

        lgu_part: Optional[str] = None
        op_part: Optional[str] = None
        op_col_pos: Optional[int] = None

        if len(raw_parts) >= 2 and OPINION_RE.match(raw_parts[1]):
            col_pos = raw_ln.find(raw_parts[1])
            if col_pos < 58:
                lgu_part = raw_parts[0]
                op_part = raw_parts[1]
                op_col_pos = col_pos

        if op_part is None:
            head_win = raw_ln[:max(reas_col + 16, 65)].rstrip()
            m_tail = re.search(
                rf"^\s*(.{{2,45}}?)\s+({UNQUALIFIED}(?:\s*/\s*Unmodified|\s*/)?|Unmodified(?:\s*/)?|{QUALIFIED}(?:\s*/\s*Modified|\s*/)?|Modified(?:\s*/\s*Qualified|\s*/)?|Adverse(?:\s+Opinion)?|Disclaimer(?:\s+of\s+Opinion)?|No\s+Opinion|Management(?:\s+Letter)?|Not\s+Audited|Not\s+Submitted)(?:\s{2,}|\s+[•\uf0b7\-]|$)",
                head_win,
                re.I,
            )
            if m_tail:
                lgu_cand = m_tail.group(1).strip()
                if not lgu_cand.startswith(("•", "\uf0b7", "-", "*")):
                    lgu_part = p3.normalize_space(lgu_cand)
                    op_part = p3.normalize_space(m_tail.group(2))
                    op_col_pos = m_tail.start(2)

        # Tier header check (only if no opinion matched on this line)
        lc_strip = p3.normalize_space(raw_ln[:reas_col].rstrip())
        if op_part is None:
            if re.match(r"^Provinces\s*:?$", lc_strip, re.I):
                current_tier = "province"
                current_province = ""
                has_explicit_provinces_header = True
                pending_lgu_lines.clear()
                last_record = None
                continue
            # A bare 'City' can also be the wrapped end of a name ('Kabankalan' + 'City'). It is a header only
            # when it stands alone on its line and the row above it isn't a city.
            is_wrapped_city_name = lc_strip.lower() == "city" and (
                s.lower() != "city" or (last_record is not None and last_record["lgu_type"] == "city")
            )
            if re.match(rf"^{CITY_HEADER}\s*:?$", lc_strip, re.I) and not is_wrapped_city_name:
                current_tier = "city"
                if has_explicit_provinces_header:
                    current_province = ""
                pending_lgu_lines.clear()
                last_record = None
                continue
            m_mun_prov = re.match(rf"^{MUNICIPALITY_HEADER}\s+(?:of|in)\s+(.+)$", lc_strip, re.I)
            if m_mun_prov:
                current_tier = "municipality"
                p_norm = norm_prov_vol2(m_mun_prov.group(1))
                if p_norm:
                    current_province = p_norm
                pending_lgu_lines.clear()
                last_record = None
                continue
            if re.match(rf"^{MUNICIPALITY_HEADER}\s*:?$", lc_strip, re.I):
                current_tier = "municipality"
                pending_lgu_lines.clear()
                last_record = None
                continue
            if re.match(r"^(?:Other\s+)?Component\s+(?:Units?|Entities)\s*:?$", lc_strip, re.I):
                current_tier = "component_unit"
                pending_lgu_lines.clear()
                last_record = None
                continue

        if op_part is not None and lgu_part:
            if op_col_pos is not None:
                last_op_col = max(14, op_col_pos)
            raw_name_no_num = re.sub(r"^\d+\.\s*", "", lgu_part).strip()
            if pending_lgu_lines:
                raw_name_full = " ".join(pending_lgu_lines + [raw_name_no_num]).strip()
                pending_lgu_lines.clear()
            else:
                raw_name_full = raw_name_no_num

            raw_name_clean = re.sub(r"\*+$", "", raw_name_full).strip()
            raw_name_clean = re.sub(r"\s+\(.*?(?:submitted|late|as of).*?\)$", "", raw_name_clean, flags=re.I).strip()
            if not raw_name_clean or len(raw_name_clean) <= 1 or raw_name_clean in ("/", "-", "–"):
                last_record = None
                continue

            # A province printed again at the top of the next page continues the same entry
            if (
                last_record is not None
                and last_record["lgu_type"] == "province"
                and page_num == last_record["source_page"] + 1
                and norm_prov_vol2(raw_name_clean) == last_record["canonical_name"]
            ):
                tail = raw_ln[(op_col_pos or 0) + len(op_part):].strip()
                if tail:
                    last_record["reason_lines"].append((page_num, tail))
                continue

            # Determine tier for this row
            row_tier = current_tier
            if any(kw in raw_name_clean.upper() for kw in COMP_UNIT_KEYWORDS):
                row_tier = "component_unit"
            elif row_tier is None:
                p_hit = norm_prov_vol2(raw_name_clean)
                if p_hit:
                    row_tier = "province"
                elif current_region == "NCR":
                    row_tier = "city"
            elif row_tier == "province":
                p_hit = norm_prov_vol2(raw_name_clean)
                if not p_hit and "PROVINCE" not in raw_name_clean.upper() and not raw_ln[indent:max(last_op_col - 1, indent)].strip():
                    row_tier = "component_unit"
            elif row_tier in ("city", "municipality") and not has_explicit_provinces_header and current_region != "NCR":
                p_cand = norm_prov_vol2(raw_name_clean)
                if p_cand and p_cand != current_province and p_cand not in seen_provinces and not re.match(r"^\d+\.", lgu_part):
                    if raw_name_clean.upper().startswith("PROVINCE") or is_followed_by_tier_header(li, p_cand):
                        row_tier = "province"

            if row_tier is None:
                row_tier = "municipality" if current_province else "city"

            if row_tier == "province":
                canon_prov = norm_prov_vol2(raw_name_clean) or p3.normalize_province_name(raw_name_clean)
                current_province = canon_prov
                seen_provinces.add(canon_prov)
                prov_name = ""
                canon_name = canon_prov
            elif row_tier == "city":
                canon_name = p3.canonicalize_lgu_name(raw_name_clean, "city", current_region)
                if canon_name == "Pateros" and current_region == "NCR":
                    row_tier = "municipality"
                    prov_name = ""
                else:
                    prov_name = p3.resolve_city_province(canon_name, current_region, current_province)
            elif row_tier == "municipality":
                prov_name = current_province
                canon_name = p3.canonicalize_lgu_name(raw_name_clean, "municipality", current_region)
            else:
                prov_name = current_province if current_region != "NCR" else ""
                canon_name = raw_name_clean

            canon_reg = p3.resolve_canonical_region(current_region, row_tier, prov_name, canon_name)
            if current_region == "NIR" or canon_prov_in_nir(prov_name, canon_name):
                if current_region == "NIR":
                    canon_reg = "NIR"

            op_norm, op_raw = normalize_opinion_label(op_part)
            reason_lines: List[Tuple[int, str]] = []
            reason_col = reas_col
            if op_col_pos is not None:
                tail_start = op_col_pos + len(op_part)
                raw_tail = raw_ln[tail_start:]
                if raw_tail.strip():
                    lead_spaces = len(raw_tail) - len(raw_tail.lstrip(" "))
                    reason_col = max(18, tail_start + lead_spaces)
                    reason_lines.append((page_num, raw_tail.strip()))

            rec = {
                "fiscal_year": fy,
                "lgu_type": row_tier,
                "reported_region_code": current_region,
                "canonical_region_code": canon_reg,
                "province_name": prov_name,
                "raw_lgu_name": raw_name_clean,
                "canonical_name": canon_name,
                "audit_opinion": op_norm,
                "raw_opinion": op_raw,
                "source_file": Path(member).name,
                "source_page": page_num,
                "reason_col": reason_col,
                "reason_lines": reason_lines,
            }
            records.append(rec)
            last_record = rec
            continue

        # No opinion on this low-indent line:
        lgu_col_slice = raw_ln[:max(last_op_col - 1, 18)].strip()
        no_num = re.sub(r"^\d+\.\s*", "", lc_strip).strip()

        # 1) Province sub-header inside Municipalities MUST run BEFORE last_record continuation!
        #    (otherwise 'ILOCOS SUR' / 'LA UNION' / 'DINAGAT ISLANDS' gets appended to the previous town!)
        if current_tier == "municipality":
            cand_joined = p3.normalize_space(" ".join(pending_lgu_lines + [no_num])) if pending_lgu_lines else no_num
            p_sub = norm_prov_vol2(cand_joined) or norm_prov_vol2(no_num)
            if p_sub and (cand_joined.isupper() or no_num.isupper() or lc_strip.endswith(":") or "PROVINCE" in u or not pending_lgu_lines):
                current_province = p_sub
                pending_lgu_lines.clear()
                last_record = None
                continue

        # 2) Check ONLY the LGU column slice [0 : last_op_col - 1] if continuing `last_record`'s wrapped name
        if last_record is not None and last_record["source_page"] == page_num and lgu_col_slice and not re.match(r"^\d+\.", lgu_col_slice):
            lgu_cont = p3.normalize_space(lgu_col_slice)
            op_gap_empty = not raw_ln[max(last_op_col - 1, 18):max(last_op_col + 8, 28)].strip()
            if (
                lgu_cont
                and 2 <= len(lgu_cont) < 30
                and lgu_cont not in ("Modified", "Unmodified", "Qualified", "Letter", "Opinion", "of Opinion")
                and not lgu_cont.startswith(("•", "\uf0b7", "-", "*", "(", "/"))
            ):
                combined = p3.normalize_space(f"{last_record['raw_lgu_name']} {lgu_cont}")
                p_comb = norm_prov_vol2(combined)
                if p_comb:
                    last_record["raw_lgu_name"] = combined
                    last_record["canonical_name"] = p_comb
                    last_record["lgu_type"] = "province"
                    last_record["province_name"] = ""
                    current_province = p_comb
                    seen_provinces.add(p_comb)
                    last_record["canonical_region_code"] = p3.resolve_canonical_region(
                        current_region, "province", "", p_comb
                    )
                    rt_start = max(last_record["reason_col"] - 2, last_op_col + 8)
                    rt = raw_ln[rt_start:].strip()
                    if rt:
                        last_record["reason_lines"].append((page_num, rt))
                    continue
                if op_gap_empty or any(kw in lgu_cont.upper() for kw in COMP_UNIT_KEYWORDS):
                    last_record["raw_lgu_name"] = combined
                    if any(kw in combined.upper() for kw in COMP_UNIT_KEYWORDS) or last_record["lgu_type"] == "component_unit":
                        last_record["lgu_type"] = "component_unit"
                        last_record["canonical_name"] = combined
                    elif last_record["lgu_type"] == "city":
                        c_new = p3.canonicalize_lgu_name(combined, "city", current_region)
                        last_record["canonical_name"] = c_new
                        last_record["province_name"] = p3.resolve_city_province(c_new, current_region, current_province)
                    elif last_record["lgu_type"] == "municipality":
                        last_record["canonical_name"] = p3.canonicalize_lgu_name(combined, "municipality", current_region)
                    rt_start = max(last_record["reason_col"] - 2, last_op_col + 8)
                    rt = raw_ln[rt_start:].strip()
                    if rt:
                        last_record["reason_lines"].append((page_num, rt))
                    continue

        # 3) Wrapped LGU name prefix BEFORE an opinion row (e.g., 'Pamantasan ng\nLungsod ng\nMaynila   Unmodified')
        if (
            lgu_col_slice
            and len(lgu_col_slice) < 40
            and not lgu_col_slice.startswith(("•", "-", "\uf0b7", "*"))
            and not lgu_col_slice.endswith((".", ";", ",", "*"))
        ):
            pending_lgu_lines.append(re.sub(r"^\d+\.\s*", "", lgu_col_slice).strip())
            if len(pending_lgu_lines) > 3:
                pending_lgu_lines.pop(0)
        else:
            pending_lgu_lines.clear()
            last_record = None

    return records


def canon_prov_in_nir(prov_name: str, canon_name: str) -> bool:
    return prov_name in ("Negros Occidental", "Negros Oriental", "Siquijor") or canon_name in (
        "Negros Occidental", "Negros Oriental", "Siquijor"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse 2017-2025 Volume II Part I Audit Opinions & Findings")
    parser.add_argument("--zip", default="COA_LGU_AFR_2002-2025.zip")
    parser.add_argument("--db", default="data/lgu_financials.sqlite")
    parser.add_argument("--out", default="data/audit_opinions_report.json")
    args = parser.parse_args()

    zip_path = Path(args.zip)
    conn = sqlite3.connect(args.db)
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS lgu_audit_findings (
            finding_id INTEGER PRIMARY KEY AUTOINCREMENT,
            fiscal_year INTEGER NOT NULL,
            lgu_id INTEGER NOT NULL REFERENCES lgus(lgu_id),
            lgu_type TEXT NOT NULL CHECK (lgu_type IN ('province', 'city', 'municipality', 'regional_gov', 'component_unit')),
            canonical_region_code TEXT NOT NULL REFERENCES regions(region_code),
            audit_opinion TEXT NOT NULL CHECK (audit_opinion IN ('Unmodified', 'Qualified', 'Adverse', 'Disclaimer', 'Not Audited')),
            finding_order INTEGER NOT NULL,
            category TEXT NOT NULL,
            finding_text TEXT NOT NULL,
            amount_mentioned_php REAL,
            source_file TEXT NOT NULL,
            source_page INTEGER NOT NULL,
            UNIQUE (fiscal_year, lgu_id, finding_order)
        );
        CREATE INDEX IF NOT EXISTS idx_audit_findings_lgu_year
            ON lgu_audit_findings (lgu_id, fiscal_year);
        CREATE INDEX IF NOT EXISTS idx_audit_findings_year_cat
            ON lgu_audit_findings (fiscal_year, category);
        """
    )
    lgu_cache: Dict[Tuple[str, str, str], int] = {
        (r[1], r[2], r[3]): r[0]
        for r in conn.execute("SELECT lgu_id, lgu_type, province_name, canonical_name FROM lgus")
    }

    report = []
    for fy in YEARS:
        print(f"[{fy}] Parsing Volume II Part I Audit Opinions & Findings...", flush=True)
        conn.execute("DELETE FROM lgu_audit_opinions WHERE fiscal_year = ?", (fy,))
        conn.execute("DELETE FROM lgu_audit_findings WHERE fiscal_year = ?", (fy,))

        recs = parse_year_opinions(zip_path, fy)
        inserted = 0
        findings_inserted = 0
        collisions = []
        tier_counts = Counter()
        op_counts = Counter()
        cat_counts = Counter()

        for r in recs:
            lgu_id = p3.get_or_create_lgu(
                conn, lgu_cache, r["lgu_type"], r["province_name"], r["canonical_name"], r["canonical_region_code"]
            )
            try:
                conn.execute(
                    """
                    INSERT INTO lgu_audit_opinions (
                        fiscal_year, lgu_id, lgu_type, reported_region_code, canonical_region_code,
                        province_name, raw_lgu_name, audit_opinion, raw_opinion, source_file, source_page
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        r["fiscal_year"], lgu_id, r["lgu_type"], r["reported_region_code"],
                        r["canonical_region_code"], r["province_name"], r["raw_lgu_name"],
                        r["audit_opinion"], r["raw_opinion"], r["source_file"], r["source_page"],
                    ),
                )
                inserted += 1
                tier_counts[r["lgu_type"]] += 1
                op_counts[r["audit_opinion"]] += 1

                findings = extract_structured_findings(r.get("reason_lines", []), r["audit_opinion"])
                for f in findings:
                    conn.execute(
                        """
                        INSERT INTO lgu_audit_findings (
                            fiscal_year, lgu_id, lgu_type, canonical_region_code, audit_opinion,
                            finding_order, category, finding_text, amount_mentioned_php, source_file, source_page
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            r["fiscal_year"],
                            lgu_id,
                            r["lgu_type"],
                            r["canonical_region_code"],
                            r["audit_opinion"],
                            f["finding_order"],
                            f["category"],
                            f["finding_text"],
                            f["amount_mentioned_php"],
                            r["source_file"],
                            f["source_page"],
                        ),
                    )
                    findings_inserted += 1
                    cat_counts[f["category"]] += 1
            except sqlite3.IntegrityError as exc:
                collisions.append({
                    "fy": fy,
                    "type": r["lgu_type"],
                    "prov": r["province_name"],
                    "name": r["canonical_name"],
                    "page": r["source_page"],
                    "err": str(exc),
                })

        print(
            f"       inserted={inserted}, findings={findings_inserted}, tiers={dict(tier_counts)}, opinions={dict(op_counts)}, collisions={len(collisions)}",
            flush=True,
        )
        report.append({
            "fiscal_year": fy,
            "parsed": len(recs),
            "inserted": inserted,
            "findings_inserted": findings_inserted,
            "tiers": dict(tier_counts),
            "opinions": dict(op_counts),
            "finding_categories": dict(cat_counts),
            "collision_count": len(collisions),
            "collisions_sample": collisions[:20],
        })

    conn.commit()
    conn.close()
    Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

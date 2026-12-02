"""Shared utilities, PDF extraction wrappers, and entity registry for COA NGA AFR."""

from __future__ import annotations

import hashlib
import re
import sqlite3
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

ZIP_PATH = Path("/home/jason/projects/lgu-audit/COA_NGA_AFR_1997-2025.zip")
SCHEMA_PATH = Path("/home/jason/projects/lgu-audit/schema_nga.sql")
NUMERIC_TOKEN_RE = re.compile(r"^[\(\)\d,\.\-]+$")

# Canonical Department / Constitutional Office definitions (modern + historical)
DEPARTMENT_META: dict[str, tuple[str, str]] = {
    "Congress of the Philippines": ("CONGRESS", "legislative"),
    "Joint Legislative-Executive Councils": ("JLEC", "legislative"),
    "Office of the President": ("OP", "executive"),
    "Office of the Vice-President": ("OVP", "executive"),
    "Department of Agrarian Reform": ("DAR", "executive"),
    "Department of Agriculture": ("DA", "executive"),
    "Department of Budget and Management": ("DBM", "executive"),
    "Department of Education": ("DepEd", "executive"),
    "State Universities and Colleges": ("SUCs", "sucs"),
    "Department of Energy": ("DOE", "executive"),
    "Department of Environment and Natural Resources": ("DENR", "executive"),
    "Department of Finance": ("DOF", "executive"),
    "Department of Foreign Affairs": ("DFA", "executive"),
    "Department of Health": ("DOH", "executive"),
    "Department of Human Settlements and Urban Development": ("DHSUD", "executive"),
    "Housing and Urban Development Coordinating Council": ("HUDCC", "executive"),
    "Department of Information and Communications Technology": ("DICT", "executive"),
    "Department of the Interior and Local Government": ("DILG", "executive"),
    "Department of Justice": ("DOJ", "executive"),
    "Department of Labor and Employment": ("DOLE", "executive"),
    "Department of Migrant Workers": ("DMW", "executive"),
    "Department of National Defense": ("DND", "executive"),
    "Department of Public Works and Highways": ("DPWH", "executive"),
    "Department of Science and Technology": ("DOST", "executive"),
    "Department of Social Welfare and Development": ("DSWD", "executive"),
    "Department of Tourism": ("DOT", "executive"),
    "Department of Trade and Industry": ("DTI", "executive"),
    "Department of Transportation": ("DOTr", "executive"),
    "Department of Transportation and Communications": ("DOTC", "executive"),
    "Department of Economy, Planning, and Development": ("DEPDev", "executive"),
    "National Economic and Development Authority": ("NEDA", "executive"),
    "Presidential Communications Office": ("PCO", "executive"),
    "Presidential Communications Operations Office": ("PCOO", "executive"),
    "Other Executive Offices": ("OEO", "executive"),
    "Autonomous Region in Muslim Mindanao": ("ARMM", "other"),
    "Bangsamoro Autonomous Region in Muslim Mindanao": ("BARMM", "other"),
    "The Judiciary": ("JUDICIARY", "judiciary"),
    "Civil Service Commission": ("CSC", "constitutional"),
    "Commission on Audit": ("COA", "constitutional"),
    "Commission on Elections": ("COMELEC", "constitutional"),
    "Office of the Ombudsman": ("OMB", "constitutional"),
    "Commission on Human Rights": ("CHR", "constitutional"),
    "Metropolitan Manila Development Authority": ("MMDA", "other"),
}

DEPT_ALIASES: dict[str, str] = {
    "office of the vice president": "Office of the Vice-President",
    "office of the vice-president": "Office of the Vice-President",
    "state universities and colleges (sucs)": "State Universities and Colleges",
    "sucs": "State Universities and Colleges",
    "judiciary": "The Judiciary",
    "national economic and development authority": "Department of Economy, Planning, and Development",
    "department of economy, planning and development": "Department of Economy, Planning, and Development",
    "department of economy, planning, and development": "Department of Economy, Planning, and Development",
    "department of economy, planning, and development (formerly national economic and development authority)": "Department of Economy, Planning, and Development",
    "department of environment & natural resources": "Department of Environment and Natural Resources",
    "department of information & communications technology": "Department of Information and Communications Technology",
    "department of information and communication technology": "Department of Information and Communications Technology",
    "department of the information and communications technology": "Department of Information and Communications Technology",
    "office of the press secretary": "Presidential Communications Office",
    "presidential communications operations office": "Presidential Communications Office",
    "presidential communications development and strategic planning office": "Presidential Communications Office",
    "department of interior and local government": "Department of the Interior and Local Government",
    "metropolitan manila development authority (mmda)": "Metropolitan Manila Development Authority",
    "autonomous region in muslim mindanao (armm)": "Autonomous Region in Muslim Mindanao",
    "bangsamoro autonomous region in muslim mindanao (barmm)": "Bangsamoro Autonomous Region in Muslim Mindanao",
    "department of transportation & communications": "Department of Transportation and Communications",
    "department of transportation and communications": "Department of Transportation and Communications",
    "joint legislative-executive councils": "Joint Legislative-Executive Councils",
    "housing and urban development coordinating council": "Housing and Urban Development Coordinating Council",
}


def get_year_spec(year: int) -> dict:
    """Return archive filenames, accounting standard, and structural era for a given CY (1997-2025)."""
    if year >= 2020:
        std = "IPSAS"
    elif year >= 2014:
        std = "PPSAS"
    elif year >= 2002:
        std = "NGAS"
    else:
        std = "PRE-NGAS"

    if year >= 2014:
        return {
            "year": year,
            "era": "era_a",
            "standard": std,
            "vol1": f"{year}_NGA_Volume_I.pdf",
            "vol2": f"{year}_NGA_Volume_II.pdf",
        }
    if year >= 2002:
        return {
            "year": year,
            "era": "era_b",
            "standard": std,
            "vol1": f"{year}_NGA_Volume_I-A.pdf",
            "vol2": f"{year}_NGA_Volume_I-B.pdf",
        }
    if year == 2001:
        return {
            "year": year,
            "era": "era_c",
            "standard": std,
            "vol1": "2001_NGA.pdf",
            "vol2": None,
        }
    return {
        "year": year,
        "era": "era_c",
        "standard": std,
        "vol1": f"{year}_NGA_Report_Highlights.pdf",
        "vol2": None,
    }

# Curated acronyms & short-names mapped to canonical agency names or (dept, agency)
CURATED_AGENCY_ALIASES: dict[str, tuple[str, str | None]] = {
    # Department Propers / OSEC
    "OP": ("Office of the President", "Office of the President Proper"),
    "OP-Proper": ("Office of the President", "Office of the President Proper"),
    "OVP": ("Office of the Vice-President", "Office of the Vice-President Proper"),
    "DAR": ("Department of Agrarian Reform", "Office of the Secretary"),
    "DA": ("Department of Agriculture", "Office of the Secretary"),
    "DA-OSEC": ("Department of Agriculture", "Office of the Secretary"),
    "DBM": ("Department of Budget and Management", "Office of the Secretary"),
    "DepEd": ("Department of Education", "Office of the Secretary"),
    "DepEd-OSEC": ("Department of Education", "Office of the Secretary"),
    "DOE": ("Department of Energy", "Office of the Secretary"),
    "DENR": ("Department of Environment and Natural Resources", "Office of the Secretary"),
    "DENR-OSEC": ("Department of Environment and Natural Resources", "Office of the Secretary"),
    "DOF": ("Department of Finance", "Office of the Secretary"),
    "DFA": ("Department of Foreign Affairs", "Office of the Secretary"),
    "DOH": ("Department of Health", "Office of the Secretary"),
    "DOH-OSEC": ("Department of Health", "Office of the Secretary"),
    "DHSUD": ("Department of Human Settlements and Urban Development", "Office of the Secretary"),
    "DICT": ("Department of Information and Communications Technology", "Office of the Secretary"),
    "DILG": ("Department of the Interior and Local Government", "Office of the Secretary"),
    "DOJ": ("Department of Justice", "Office of the Secretary"),
    "DOLE": ("Department of Labor and Employment", "Office of the Secretary"),
    "DMW": ("Department of Migrant Workers", "Office of the Secretary"),
    "DND": ("Department of National Defense", "Office of the Secretary"),
    "DPWH": ("Department of Public Works and Highways", "Office of the Secretary"),
    "DPWH-OSEC": ("Department of Public Works and Highways", "Office of the Secretary"),
    "DOST": ("Department of Science and Technology", "Office of the Secretary"),
    "DOST-OSEC": ("Department of Science and Technology", "Office of the Secretary"),
    "DOST- OSEC": ("Department of Science and Technology", "Office of the Secretary"),
    "Department of Science and Technology - Office of the Secretary": ("Department of Science and Technology", "Office of the Secretary"),
    "DSWD": ("Department of Social Welfare and Development", "Office of the Secretary"),
    "DOT": ("Department of Tourism", "Office of the Secretary"),
    "DTI": ("Department of Trade and Industry", "Office of the Secretary"),
    "DOTr": ("Department of Transportation", "Office of the Secretary"),
    "DOTR": ("Department of Transportation", "Office of the Secretary"),
    "DOTr-CO": ("Department of Transportation", "Office of the Secretary"),
    "DOTr- CO": ("Department of Transportation", "Office of the Secretary"),
    "NEDA": ("Department of Economy, Planning, and Development", "Office of the Director-General"),
    "DEPDev": ("Department of Economy, Planning, and Development", "Office of the Secretary"),
    "PCO": ("Presidential Communications Office", "Presidential Communications Office (Proper)"),
    # Full Dept Names -> Office of the Secretary (for Commitment Fees & Findings)
    "Department of Public Works and Highways": ("Department of Public Works and Highways", "Office of the Secretary"),
    "Department of Transportation": ("Department of Transportation", "Office of the Secretary"),
    "Department of Health": ("Department of Health", "Office of the Secretary"),
    "Department of Agriculture": ("Department of Agriculture", "Office of the Secretary"),
    "Department of Finance": ("Department of Finance", "Office of the Secretary"),
    "Department of Education": ("Department of Education", "Office of the Secretary"),
    "Department of Social Welfare and Development": ("Department of Social Welfare and Development", "Office of the Secretary"),
    "Department of Agrarian Reform": ("Department of Agrarian Reform", "Office of the Secretary"),
    "Department of Environment and Natural Resources": ("Department of Environment and Natural Resources", "Office of the Secretary"),
    # Constitutional / Legislative / Judiciary / MMDA
    "CSC": ("Civil Service Commission", "Civil Service Commission Proper"),
    "COA": ("Commission on Audit", "Commission on Audit"),
    "COMELEC": ("Commission on Elections", "Commission on Elections"),
    "OMB": ("Office of the Ombudsman", "Office of the Ombudsman"),
    "CHR": ("Commission on Human Rights", "Commission on Human Rights"),
    "MMDA": ("Metropolitan Manila Development Authority", "Metropolitan Manila Development Authority"),
    "SC": ("The Judiciary", "Supreme Court of the Philippines and the Lower Courts"),
    "SCP": ("The Judiciary", "Supreme Court of the Philippines and the Lower Courts"),
    "Supreme Court of the Philippines": ("The Judiciary", "Supreme Court of the Philippines and the Lower Courts"),
    "CA": ("The Judiciary", "Court of Appeals"),
    "SB": ("The Judiciary", "Sandiganbayan"),
    "CTA": ("The Judiciary", "Court of Tax Appeals"),
    "PET": ("The Judiciary", "Presidential Electoral Tribunal"),
    "SET": ("Congress of the Philippines", "Senate Electoral Tribunal"),
    "HRET": ("Congress of the Philippines", "House of Representatives Electoral Tribunal"),
    "HOR": ("Congress of the Philippines", "House of Representatives"),
    "HRep": ("Congress of the Philippines", "House of Representatives"),
    "Senate": ("Congress of the Philippines", "Senate of the Philippines"),
    "Senate of the Philippines": ("Congress of the Philippines", "Senate of the Philippines"),
    # Major Bureaus & Attached Agencies
    "BIR": ("Department of Finance", "Bureau of Internal Revenue"),
    "BOC": ("Department of Finance", "Bureau of Customs"),
    "BTr": ("Department of Finance", "Bureau of the Treasury"),
    "BTr - Proper": ("Department of Finance", "Bureau of the Treasury"),
    "BTr-Proper": ("Department of Finance", "Bureau of the Treasury"),
    "Bureau of the Treasury (BTr) - Proper": ("Department of Finance", "Bureau of the Treasury"),
    "Bureau of the Treasury - National Government": ("Department of Finance", "Bureau of the Treasury"),
    "BTr-NG": ("Department of Finance", "Bureau of the Treasury"),
    "BTr- NG": ("Department of Finance", "Bureau of the Treasury"),
    "Bureau of Treasury": ("Department of Finance", "Bureau of the Treasury"),
    "BLGF": ("Department of Finance", "Bureau of Local Government Finance"),
    "IC": ("Department of Finance", "Insurance Commission"),
    "NTRC": ("Department of Finance", "National Tax Research Center"),
    "PMO": ("Department of Finance", "Privatization and Management Office"),
    "SEC": ("Department of Finance", "Securities and Exchange Commission"),
    "CBAA": ("Department of Finance", "Central Board of Assessment Appeals"),
    "PS": ("Department of Budget and Management", "Procurement Service"),
    "PS-DBM": ("Department of Budget and Management", "Procurement Service"),
    "GPPB-TSO": ("Department of Budget and Management", "Government Procurement Policy Board-Technical Support Office"),
    "BFAR": ("Department of Agriculture", "Bureau of Fisheries and Aquatic Resources"),
    "ACPC": ("Department of Agriculture", "Agricultural Credit Policy Council"),
    "ATI": ("Department of Agriculture", "Agricultural Training Institute"),
    "BAI": ("Department of Agriculture", "Bureau of Animal Industry"),
    "BPI": ("Department of Agriculture", "Bureau of Plant Industry"),
    "BSWM": ("Department of Agriculture", "Bureau of Soils and Water Management"),
    "FPA": ("Department of Agriculture", "Fertilizer and Pesticide Authority"),
    "NMIS": ("Department of Agriculture", "National Meat Inspection Service"),
    "NFRDI": ("Department of Agriculture", "National Fisheries Research and Development Institute"),
    "National Fisheries Research and Development Authority": ("Department of Agriculture", "National Fisheries Research and Development Institute"),
    "PCC": ("Department of Agriculture", "Philippine Carabao Center"),
    "PhilFIDA": ("Department of Agriculture", "Philippine Fiber Industry Development Authority"),
    "PhilMech": ("Department of Agriculture", "Philippine Center for Postharvest Development and Mechanization"),
    "PCA": ("Department of Agriculture", "Philippine Coconut Authority"),
    "NTA": ("Department of Agriculture", "National Tobacco Administration"),
    "NIA": ("Department of Agriculture", "National Irrigation Administration"),
    "PNP": ("Department of the Interior and Local Government", "Philippine National Police"),
    "BFP": ("Department of the Interior and Local Government", "Bureau of Fire Protection"),
    "BJMP": ("Department of the Interior and Local Government", "Bureau of Jail Management and Penology"),
    "LGA": ("Department of the Interior and Local Government", "Local Government Academy"),
    "NAPOLCOM": ("Department of the Interior and Local Government", "National Police Commission"),
    "NBI": ("Department of Justice", "National Bureau of Investigation"),
    "BI": ("Department of Justice", "Bureau of Immigration"),
    "BuCor": ("Department of Justice", "Bureau of Corrections"),
    "LRA": ("Department of Justice", "Land Registration Authority"),
    "PAO": ("Department of Justice", "Public Attorney's Office"),
    "PPA": ("Department of Justice", "Parole and Probation Administration"),
    "OSG": ("Department of Justice", "Office of the Solicitor General"),
    "PCG": ("Department of Transportation", "Philippine Coast Guard"),
    "LTO": ("Department of Transportation", "Land Transportation Office"),
    "LTFRB": ("Department of Transportation", "Land Transportation Franchising and Regulatory Board"),
    "MARINA": ("Department of Transportation", "Maritime Industry Authority"),
    "CAB": ("Department of Transportation", "Civil Aeronautics Board"),
    "TRB": ("Department of Transportation", "Toll Regulatory Board"),
    "OTS": ("Department of Transportation", "Office for Transportation Security"),
    "GHQ": ("Department of National Defense", "General Headquarters"),
    "GHQ, AFP": ("Department of National Defense", "General Headquarters"),
    "PA": ("Department of National Defense", "Philippine Army (Land Forces)"),
    "PAF": ("Department of National Defense", "Philippine Air Force (Air Forces)"),
    "PN": ("Department of National Defense", "Philippine Navy (Naval Forces)"),
    "OCD": ("Department of National Defense", "Office of Civil Defense"),
    "PVAO": ("Department of National Defense", "Philippine Veterans Affairs Office (Proper)"),
    "VMMC": ("Department of National Defense", "Veterans Memorial Medical Center"),
    "GA": ("Department of National Defense", "Government Arsenal"),
    "NDCP": ("Department of National Defense", "National Defense College of the Philippines"),
    "PMA": ("Department of National Defense", "Philippine Military Academy"),
    "AFPCES": ("Department of National Defense", "Commissary and Exchange Service"),
    "AFP-CES": ("Department of National Defense", "Commissary and Exchange Service"),
    "AFP-Commissary and Exchange Service": ("Department of National Defense", "Commissary and Exchange Service"),
    "PAGASA": ("Department of Science and Technology", "Philippine Atmospheric, Geophysical and Astronomical Services Administration"),
    "PHIVOLCS": ("Department of Science and Technology", "Philippine Institute of Volcanology and Seismology"),
    "ASTI": ("Department of Science and Technology", "Advanced Science and Technology Institute"),
    "FNRI": ("Department of Science and Technology", "Food and Nutrition Research Institute"),
    "ITDI": ("Department of Science and Technology", "Industrial Technology Development Institute"),
    "SEI": ("Department of Science and Technology", "Science Education Institute"),
    "PSHS": ("Department of Science and Technology", "Philippine Science High School"),
    "PCAARRD": ("Department of Science and Technology", "Philippine Council for Agriculture, Aquatic and Natural Resources Research and Development"),
    "PCHRD": ("Department of Science and Technology", "Philippine Council for Health Research and Development"),
    "PCIEERD": ("Department of Science and Technology", "Philippine Council for Industry, Energy and Emerging Technology Research and Development"),
    "TAPI": ("Department of Science and Technology", "Technology Application and Promotion Institute"),
    "NRCP": ("Department of Science and Technology", "National Research Council of the Philippines"),
    "EMB": ("Department of Environment and Natural Resources", "Environmental Management Bureau"),
    "MGB": ("Department of Environment and Natural Resources", "Mines and Geosciences Bureau"),
    "NAMRIA": ("Department of Environment and Natural Resources", "National Mapping and Resource Information Authority"),
    "NWRB": ("Department of Environment and Natural Resources", "National Water Resources Board"),
    "PCSDS": ("Department of Environment and Natural Resources", "Palawan Council for Sustainable Development Staff"),
    "OWWA": ("Department of Migrant Workers", "Overseas Workers Welfare Administration"),
    "TESDA": ("Department of Labor and Employment", "Technical Education and Skills Development Authority"),
    "NLRC": ("Department of Labor and Employment", "National Labor Relations Commission"),
    "POEA": ("Department of Migrant Workers", "Office of the Secretary"),
    "PSA": ("Department of Economy, Planning, and Development", "Philippine Statistics Authority"),
    "PPPCP": ("Department of Economy, Planning, and Development", "Public-Private Partnership Center of the Philippines"),
    "CPD": ("Department of Economy, Planning, and Development", "Commission on Population and Development"),
    "CHED": ("Other Executive Offices", "Commission on Higher Education"),
    "AMLC": ("Other Executive Offices", "Anti-Money Laundering Council"),
    "ARTA": ("Other Executive Offices", "Anti-Red Tape Authority"),
    "CCC": ("Other Executive Offices", "Climate Change Commission"),
    "CDA": ("Other Executive Offices", "Cooperative Development Authority"),
    "CFL": ("Other Executive Offices", "Komisyon sa Wikang Filipino"),
    "Commission on Filipino Language": ("Other Executive Offices", "Komisyon sa Wikang Filipino"),
    "GAB": ("Other Executive Offices", "Games and Amusement Board"),
    "Games and Amusements Board": ("Other Executive Offices", "Games and Amusement Board"),
    "DDB": ("Other Executive Offices", "Dangerous Drugs Board"),
    "ERC": ("Other Executive Offices", "Energy Regulatory Commission"),
    "GCG": ("Other Executive Offices", "Governance Commission for Government-Owned or Controlled Corporations"),
    "MinDA": ("Other Executive Offices", "Mindanao Development Authority"),
    "MTRCB": ("Other Executive Offices", "Movie and Television Review and Classification Board"),
    "NICA": ("Other Executive Offices", "National Intelligence Coordinating Agency"),
    "NSC": ("Other Executive Offices", "National Security Council"),
    "PDEA": ("Other Executive Offices", "Philippine Drug Enforcement Agency"),
    "PSC": ("Other Executive Offices", "Philippine Sports Commission"),
    "PHILSA": ("Other Executive Offices", "Philippine Space Agency"),
    "PhilSA": ("Other Executive Offices", "Philippine Space Agency"),
    "PCGG": ("Department of Justice", "Presidential Commission on Good Government"),
    "PMS": ("Office of the President", "Presidential Management Staff"),
    "BOI": ("Department of Trade and Industry", "Board of Investments"),
    "CIAP": ("Department of Trade and Industry", "Construction Industry Authority of the Philippines"),
    "IPOPHL": ("Department of Trade and Industry", "Intellectual Property Office of the Philippines"),
    "CICC": ("Department of Information and Communications Technology", "Cybercrime Investigation and Coordinating Center"),
    "DICT-CICC": ("Department of Information and Communications Technology", "Cybercrime Investigation and Coordinating Center"),
    "NPC": ("Department of Information and Communications Technology", "National Privacy Commission"),
    "NTC": ("Department of Information and Communications Technology", "National Telecommunications Commission"),
    "BBS": ("Presidential Communications Office", "Bureau of Broadcast Services"),
    "BCS": ("Presidential Communications Office", "Bureau of Communications Services"),
    "NIB": ("Presidential Communications Office", "News and Information Bureau"),
    "PIA": ("Presidential Communications Office", "Philippine Information Agency"),
    "RTVM": ("Presidential Communications Office", "Presidential Broadcast Staff (RTVM)"),
    "PBS-RTVM": ("Presidential Communications Office", "Presidential Broadcast Staff (RTVM)"),
    "PBS- RTVM": ("Presidential Communications Office", "Presidential Broadcast Staff (RTVM)"),
    "HSAC": ("Department of Human Settlements and Urban Development", "Human Settlements Adjudication Commission"),
    "UP": ("State Universities and Colleges", "University of the Philippines System"),
    "UPS": ("State Universities and Colleges", "University of the Philippines System"),
    "PUP": ("State Universities and Colleges", "Polytechnic University of the Philippines"),
    "TUP": ("State Universities and Colleges", "Technological University of the Philippines"),
    "TUPS": ("State Universities and Colleges", "Technological University of the Philippines"),
    "Technological University of the Philippines Systems": ("State Universities and Colleges", "Technological University of the Philippines"),
    "EARIST": ("State Universities and Colleges", "Eulogio \"Amang\" Rodriguez Institute of Science and Technology"),
    "RTU": ("State Universities and Colleges", "Rizal Technological University"),
    "PNU": ("State Universities and Colleges", "Philippine Normal University"),
}


@dataclass
class Word:
    x1: float
    y1: float
    x2: float
    y2: float
    text: str


@contextmanager
def extract_nga_pdfs(
    filenames: list[str], zip_path: Path = ZIP_PATH
) -> Iterator[dict[str, dict]]:
    """Extract requested PDFs from the NGA ZIP into a temp dir with sha256 & page_count."""
    with zipfile.ZipFile(zip_path) as z, tempfile.TemporaryDirectory() as td:
        out: dict[str, dict] = {}
        for fname in filenames:
            member = f"COA_NGA_AFR/{fname}" if not fname.startswith("COA_NGA_AFR/") else fname
            extracted = Path(z.extract(member, td))
            sha = hashlib.sha256(extracted.read_bytes()).hexdigest()
            info = subprocess.check_output(["pdfinfo", str(extracted)], text=True, errors="replace")
            m = re.search(r"Pages:\s*(\d+)", info)
            pages = int(m.group(1)) if m else 0
            out[Path(member).name] = {
                "path": extracted,
                "sha256": sha,
                "page_count": pages,
            }
        yield out


def pdftotext_layout(pdf_path: Path, start: int | None = None, end: int | None = None) -> list[str]:
    """Run `pdftotext -layout` and return list of page strings."""
    cmd = ["pdftotext", "-layout"]
    if start is not None:
        cmd.extend(["-f", str(start)])
    if end is not None:
        cmd.extend(["-l", str(end)])
    cmd.extend([str(pdf_path), "-"])
    txt = subprocess.check_output(cmd, text=True, errors="replace")
    pages = txt.split("\x0c")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return pages


def pdftotext_bbox_pages(pdf_path: Path, start: int, end: int) -> list[tuple[float, float, list[Word]]]:
    """Run `pdftotext -bbox-layout` and parse pages into (width, height, list[Word])."""
    cmd = ["pdftotext", "-bbox-layout", "-f", str(start), "-l", str(end), str(pdf_path), "-"]
    xml_bytes = subprocess.check_output(cmd)
    # Strip any invalid XML control characters if present
    xml_text = xml_bytes.decode("utf-8", errors="replace")
    xml_text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", xml_text)
    root = ET.fromstring(xml_text)
    pages_out: list[tuple[float, float, list[Word]]] = []
    for elem in root.iter():
        if elem.tag.endswith("page"):
            w = float(elem.attrib.get("width", "0"))
            h = float(elem.attrib.get("height", "0"))
            words: list[Word] = []
            for child in elem.iter():
                if child.tag.endswith("word") and child.text:
                    words.append(
                        Word(
                            x1=float(child.attrib["xMin"]),
                            y1=float(child.attrib["yMin"]),
                            x2=float(child.attrib["xMax"]),
                            y2=float(child.attrib["yMax"]),
                            text=child.text,
                        )
                    )
            pages_out.append((w, h, words))
    return pages_out


def group_words_to_rows(words: list[Word], y_tol: float = 3.0) -> list[list[Word]]:
    """Group Word objects by y1 baseline proximity and sort left-to-right."""
    if not words:
        return []
    sorted_words = sorted(words, key=lambda w: (w.y1, w.x1))
    rows: list[list[Word]] = []
    cur_row: list[Word] = [sorted_words[0]]
    cur_y = sorted_words[0].y1
    for w in sorted_words[1:]:
        if abs(w.y1 - cur_y) <= y_tol:
            cur_row.append(w)
        else:
            cur_row.sort(key=lambda item: item.x1)
            rows.append(cur_row)
            cur_row = [w]
            cur_y = w.y1
    cur_row.sort(key=lambda item: item.x1)
    rows.append(cur_row)
    return rows


def join_words(words: list[Word]) -> str:
    """Join sorted words into clean text."""
    return re.sub(r"\s+", " ", " ".join(w.text for w in sorted(words, key=lambda w: w.x1))).strip()


def parse_amount(token: str | None, multiplier: float = 1000.0) -> float | None:
    """Parse COA numeric tokens into exact Philippine Pesos."""
    if token is None:
        return None
    s = token.strip().replace("₱", "").replace("P", "").replace(" ", "")
    if not s or s in ("-", "—", "–", "a", "b", "c", "N/A", "n/a"):
        if s in ("-", "—", "–", "a", "b", "c"):
            return 0.0
        return None
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg = True
        s = s[1:-1]
    s = s.replace(",", "")
    if not s or s in ("-", "—"):
        return 0.0
    try:
        val = float(s) * multiplier
        return -val if neg else val
    except ValueError:
        return None


def parse_int_token(token: str | None) -> int:
    """Parse integer count token where '-' means 0."""
    if not token:
        return 0
    s = token.strip().replace(",", "")
    if s in ("-", "—", "–", ""):
        return 0
    return int(s)


def normalize_key(name: str) -> str:
    """Normalize department/agency name for fuzzy/alias matching."""
    s = name.strip().lower()
    s = s.replace("–", "-").replace("—", "-").replace("’", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"\s*\(formerly[^)]*\)", "", s)
    s = re.sub(r"\s+", " ", s)
    s = s.replace(" & ", " and ")
    # Normalize punctuation spacing around hyphens/commas
    s = re.sub(r"\s*-\s*", "-", s)
    s = s.rstrip(".,;:")
    return s


def canonical_dept_name(raw_name: str) -> str:
    """Map raw department heading to canonical department name."""
    cleaned = re.sub(r"\s+", " ", raw_name.strip())
    k = normalize_key(cleaned)
    if k in DEPT_ALIASES:
        return DEPT_ALIASES[k]
    for canon in DEPARTMENT_META:
        if normalize_key(canon) == k:
            return canon
    return cleaned


class EntityRegistry:
    """In-memory + SQLite canonical registry for departments, agencies, and aliases."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.dept_cache: dict[str, int] = {}
        self.agency_cache: dict[tuple[int, str], int] = {}
        self.alias_cache: dict[str, int] = {}
        self.acronym_cache: dict[str, list[int]] = {}
        self._load_existing()

    def _load_existing(self) -> None:
        for did, cname in self.conn.execute("SELECT id, canonical_name FROM nga_departments"):
            self.dept_cache[normalize_key(cname)] = did
        for aid, did, cname, acr in self.conn.execute(
            "SELECT id, department_id, canonical_name, acronym FROM nga_agencies"
        ):
            self.agency_cache[(did, normalize_key(cname))] = aid
            self.alias_cache.setdefault(normalize_key(cname), aid)
            if acr:
                self.acronym_cache.setdefault(acr.upper(), []).append(aid)
        for aid, raw_name in self.conn.execute("SELECT agency_id, raw_name FROM nga_agency_aliases"):
            self.alias_cache[normalize_key(raw_name)] = aid

    def get_or_create_department(self, raw_name: str) -> int:
        canon = canonical_dept_name(raw_name)
        key = normalize_key(canon)
        if key in self.dept_cache:
            return self.dept_cache[key]
        short_code, category = DEPARTMENT_META.get(canon, (None, "executive"))
        cur = self.conn.execute(
            "INSERT INTO nga_departments (canonical_name, short_code, category) VALUES (?, ?, ?)",
            (canon, short_code, category),
        )
        did = cur.lastrowid
        self.dept_cache[key] = did
        return did

    def get_or_create_agency(
        self,
        dept_id: int,
        raw_name: str,
        acronym: str | None = None,
        agency_type: str = "attached_agency",
        region: str | None = None,
        office_address: str | None = None,
        source: str = "vol2",
    ) -> int:
        cleaned = re.sub(r"\s+", " ", raw_name.strip())
        # Normalize known cross-table Vol II / Annex A spelling variants
        cleaned_norm = cleaned
        op_did = self.dept_cache.get("office of the president")
        ovp_did = self.dept_cache.get("office of the vice-president")
        cong_did = self.dept_cache.get("congress of the philippines")
        dof_did = self.dept_cache.get("department of finance")
        csc_did = self.dept_cache.get("civil service commission")
        da_did = self.dept_cache.get("department of agriculture")

        if cleaned_norm == "Senate" and dept_id == cong_did:
            cleaned_norm = "Senate of the Philippines"
        elif cleaned_norm == "The President's Offices" and dept_id == op_did:
            cleaned_norm = "Office of the President Proper"
        elif cleaned_norm in ("Office of the Vice-President Proper", "Office of the Vice President Proper") and dept_id == ovp_did:
            cleaned_norm = "Office of the Vice-President Proper"
        elif cleaned_norm == "Supreme Court of the Philippines":
            cleaned_norm = "Supreme Court of the Philippines and the Lower Courts"
        elif cleaned_norm in ("Bureau of Treasury", "Bureau of the Treasury") and dept_id == dof_did:
            cleaned_norm = "Bureau of the Treasury"
        elif cleaned_norm in ("Civil Service Commission", "Civil Service Commission Proper") and dept_id == csc_did:
            cleaned_norm = "Civil Service Commission Proper"
        elif "Post-Harvest" in cleaned_norm and dept_id == da_did:
            cleaned_norm = cleaned_norm.replace("Post-Harvest", "Postharvest")
        elif cleaned_norm.endswith("(Proper)") and "Presidential Communications" not in cleaned_norm:
            stripped = cleaned_norm[: -len("(Proper)")].strip()
            if (dept_id, normalize_key(stripped)) in self.agency_cache:
                cleaned_norm = stripped

        key = normalize_key(cleaned_norm)
        aid = self.agency_cache.get((dept_id, key))
        if aid is None:
            # Tight alphanumeric equality check within same department (e.g. hyphen/comma/space diffs)
            tight = re.sub(r"[^a-z0-9]", "", key)
            for (d, k), candidate_id in self.agency_cache.items():
                if d == dept_id and re.sub(r"[^a-z0-9]", "", k) == tight:
                    aid = candidate_id
                    break

        if aid is not None:
            # Enrich missing metadata if provided
            if office_address:
                self.conn.execute(
                    "UPDATE nga_agencies SET office_address = COALESCE(office_address, ?) WHERE id = ?",
                    (office_address, aid),
                )
            if acronym:
                self.conn.execute(
                    "UPDATE nga_agencies SET acronym = COALESCE(acronym, ?) WHERE id = ?",
                    (acronym, aid),
                )
                self.acronym_cache.setdefault(acronym.upper(), [])
                if aid not in self.acronym_cache[acronym.upper()]:
                    self.acronym_cache[acronym.upper()].append(aid)
            self.register_alias(aid, cleaned, source)
            return aid

        inferred_type = agency_type
        if "office of the secretary" in key or "proper" in key or "office of the director-general" in key:
            inferred_type = "department_proper"
        elif dept_id == self.dept_cache.get("state universities and colleges"):
            inferred_type = "suc"

        cur = self.conn.execute(
            """INSERT INTO nga_agencies
               (department_id, canonical_name, acronym, agency_type, region, office_address)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (dept_id, cleaned_norm, acronym, inferred_type, region, office_address),
        )
        aid = cur.lastrowid
        self.agency_cache[(dept_id, key)] = aid
        self.alias_cache.setdefault(key, aid)
        if acronym:
            self.acronym_cache.setdefault(acronym.upper(), []).append(aid)
        self.register_alias(aid, cleaned, source)
        if cleaned_norm != cleaned:
            self.register_alias(aid, cleaned_norm, source)
        return aid

    def register_alias(self, agency_id: int, raw_name: str, source: str) -> None:
        cleaned = re.sub(r"\s+", " ", raw_name.strip())
        if not cleaned:
            return
        k = normalize_key(cleaned)
        self.alias_cache.setdefault(k, agency_id)
        self.conn.execute(
            "INSERT OR IGNORE INTO nga_agency_aliases (agency_id, raw_name, source) VALUES (?, ?, ?)",
            (agency_id, cleaned, source),
        )

    def seed_curated_aliases(self) -> None:
        for alias, (dept_name, agency_name) in CURATED_AGENCY_ALIASES.items():
            did = self.dept_cache.get(normalize_key(dept_name))
            if not did or not agency_name:
                continue
            aid = self.agency_cache.get((did, normalize_key(agency_name)))
            if not aid:
                # Try partial prefix match within department
                tkey = normalize_key(agency_name)
                for (d, k), candidate_id in self.agency_cache.items():
                    if d == did and (tkey in k or k in tkey):
                        aid = candidate_id
                        break
            if aid:
                self.register_alias(aid, alias, "curated")
                if len(alias) <= 12:
                    self.acronym_cache.setdefault(alias.upper(), [])
                    if aid not in self.acronym_cache[alias.upper()]:
                        self.acronym_cache[alias.upper()].append(aid)

    def resolve_agency(self, raw_name: str, hint_dept_name: str | None = None) -> int | None:
        if not raw_name:
            return None
        cleaned = re.sub(r"\s+", " ", raw_name.strip())
        # Check parenthesized acronym at end: "Agency Name (ACR)"
        m_acr = re.search(r"\(([A-Za-z0-9\-/&, ]{2,20})\)\s*$", cleaned)
        acr = m_acr.group(1).strip() if m_acr else None
        base = re.sub(r"\s*\([^)]*\)\s*$", "", cleaned).strip() if m_acr else cleaned

        candidates = [cleaned, base]
        # Strip trailing campus/office qualifiers for fallback matching
        no_proper = re.sub(r"\s*-\s*(Main Office|Proper|Central Office|CO)\s*$", "", base, flags=re.I).strip()
        if no_proper and no_proper != base:
            candidates.append(no_proper)

        # If hint_dept_name given, check department-scoped match first
        if hint_dept_name:
            did = self.dept_cache.get(normalize_key(canonical_dept_name(hint_dept_name)))
            if did:
                for cand in candidates:
                    aid = self.agency_cache.get((did, normalize_key(cand)))
                    if aid:
                        return aid

        # Exact alias / normalized name match
        for cand in candidates:
            aid = self.alias_cache.get(normalize_key(cand))
            if aid:
                return aid

        # Acronym match
        for token in (acr, cleaned, base):
            if token and token.upper() in self.acronym_cache:
                aids = self.acronym_cache[token.upper()]
                if len(aids) == 1:
                    return aids[0]
                if aids:
                    return aids[0]

        # Fuzzy substring fallback if unambiguous (or longest match)
        bkey = normalize_key(base)
        if len(bkey) >= 8:
            # Strip punctuation differences like "of the" / hyphens
            bkey_tight = re.sub(r"[^a-z0-9 ]", "", bkey)
            for (did, k), aid in self.agency_cache.items():
                k_tight = re.sub(r"[^a-z0-9 ]", "", k)
                if bkey_tight == k_tight:
                    return aid
            matches = [
                aid
                for (_, k), aid in self.agency_cache.items()
                if len(k) >= 8 and (bkey == k or (bkey in k and len(bkey) / len(k) > 0.7))
            ]
            if len(matches) == 1:
                return matches[0]
        return None

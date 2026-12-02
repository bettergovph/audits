#!/usr/bin/env python3
"""
Parse Part III (Financial Profile of LGUs) from COA Annual Financial Reports (2008-2025).

Reads PDFs directly from COA_LGU_AFR_2002-2025.zip using `pdftotext -layout`,
normalizes units (exact pesos vs thousand pesos), accounting standards (NGAS/PPSAS/IPSAS),
region codes (NCR..BARMM, NIR, historical Region IV/XVI/ARMM), and LGU identities,
and writes a normalized SQLite/D1 database plus CSVs and a reconciliation report.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
import subprocess
import unicodedata
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Report configuration per fiscal year (Part III / Financial Profile tables)
# ---------------------------------------------------------------------------

REPORT_CONFIGS = [
    # (fiscal_year, zip_member, accounting_standard, default_scale_factor, lgu_cols, brgy_cols)
    (2008, "COA_LGU_AFR/2008_Volume_III.pdf",   "NGAS",  1,    9,  0),
    (2009, "COA_LGU_AFR/2009_Volume_III.pdf",   "NGAS",  1,    9,  0),
    (2010, "COA_LGU_AFR/2010_Volume_III.pdf",   "NGAS",  1,    9,  7),
    (2011, "COA_LGU_AFR/2011_Volume_III-A.pdf", "NGAS",  1000, 9,  8),
    (2012, "COA_LGU_AFR/2012_Volume_III.pdf",   "NGAS",  1,    9,  8),
    (2013, "COA_LGU_AFR/2013_Volume_III.pdf",   "NGAS",  1000, 9,  8),
    (2014, "COA_LGU_AFR/2014_Volume_I.pdf",     "NGAS",  1000, 9,  8),
    (2015, "COA_LGU_AFR/2015_Volume_I.pdf",     "PPSAS", 1000, 9,  8),
    (2016, "COA_LGU_AFR/2016_Volume_I.pdf",     "PPSAS", 1000, 9,  8),
    (2017, "COA_LGU_AFR/2017_Volume_I.pdf",     "PPSAS", 1000, 9,  8),
    (2018, "COA_LGU_AFR/2018_Volume_I.pdf",     "PPSAS", 1000, 9,  8),
    (2019, "COA_LGU_AFR/2019_Volume_I.pdf",     "PPSAS", 1000, 9,  8),
    (2020, "COA_LGU_AFR/2020_Volume_I.pdf",     "IPSAS", 1000, 10, 8),
    (2021, "COA_LGU_AFR/2021_Volume_I.pdf",     "IPSAS", 1000, 10, 8),
    (2022, "COA_LGU_AFR/2022_Volume_I.pdf",     "IPSAS", 1000, 10, 8),
    (2023, "COA_LGU_AFR/2023_Volume_I.pdf",     "IPSAS", 1000, 10, 8),
    (2024, "COA_LGU_AFR/2024_Volume_I.pdf",     "IPSAS", 1000, 10, 8),
    (2025, "COA_LGU_AFR/2025_Volume_I.pdf",     "IPSAS", 1000, 11, 8),
]


# ---------------------------------------------------------------------------
# Region & Province canonical mappings
# ---------------------------------------------------------------------------

REGION_ALIASES: Dict[str, str] = {
    "NCR": "NCR",
    "NATIONAL CAPITAL REGION": "NCR",
    "NATIONAL CAPITAL REGION (NCR)": "NCR",
    "CAR": "CAR",
    "CORDILLERA ADMINISTRATIVE REGION": "CAR",
    "CORDILLERA ADMINISTRATIVE REGION (CAR)": "CAR",
    "REGION I": "R01",
    "REGION 1": "R01",
    "REGION I - ILOCOS": "R01",
    "REGION I - ILOCOS REGION": "R01",
    "ILOCOS REGION": "R01",
    "REGION II": "R02",
    "REGION 2": "R02",
    "REGION II - CAGAYAN VALLEY": "R02",
    "CAGAYAN VALLEY": "R02",
    "REGION III": "R03",
    "REGION 3": "R03",
    "REGION III - CENTRAL LUZON": "R03",
    "CENTRAL LUZON": "R03",
    "REGION IV": "R04",
    "REGION 4": "R04",
    "REGION IV-A": "R04A",
    "REGION IV A": "R04A",
    "REGION IVA": "R04A",
    "REGION 4-A": "R04A",
    "REGION 4A": "R04A",
    "CALABARZON": "R04A",
    "REGION IV-A - CALABARZON": "R04A",
    "REGION IV-B": "R04B",
    "REGION IV B": "R04B",
    "REGION IVB": "R04B",
    "REGION 4-B": "R04B",
    "REGION 4B": "R04B",
    "MIMAROPA": "R04B",
    "MIMAROPA REGION": "R04B",
    "REGION IV-B - MIMAROPA": "R04B",
    "REGION V": "R05",
    "REGION 5": "R05",
    "REGION V - BICOL": "R05",
    "REGION V - BICOL REGION": "R05",
    "BICOL REGION": "R05",
    "REGION VI": "R06",
    "REGION 6": "R06",
    "REGION VI - WESTERN VISAYAS": "R06",
    "REGION VI - VISAYAS": "R06",
    "WESTERN VISAYAS": "R06",
    "REGION VII": "R07",
    "REGION 7": "R07",
    "REGION VII - CENTRAL VISAYAS": "R07",
    "CENTRAL VISAYAS": "R07",
    "REGION VIII": "R08",
    "REGION 8": "R08",
    "REGION VIII - EASTERN VISAYAS": "R08",
    "EASTERN VISAYAS": "R08",
    "REGION IX": "R09",
    "REGION 9": "R09",
    "REGION IX - ZAMBOANGA PENINSULA": "R09",
    "ZAMBOANGA PENINSULA": "R09",
    "REGION X": "R10",
    "REGION 10": "R10",
    "REGION X - NORTHERN MINDANAO": "R10",
    "NORTHERN MINDANAO": "R10",
    "REGION XI": "R11",
    "REGION 11": "R11",
    "REGION XI - DAVAO REGION": "R11",
    "DAVAO REGION": "R11",
    "REGION XII": "R12",
    "REGION 12": "R12",
    "REGION XII - SOCCSKSARGEN": "R12",
    "SOCCSKSARGEN": "R12",
    "REGION XIII": "R13",
    "REGION 13": "R13",
    "REGION XIII - CARAGA": "R13",
    "CARAGA": "R13",
    "CARAGA REGION": "R13",
    "REGION XVI": "NIR",   # COA 2015 mislabeled NIR as REGION XVI
    "SUB-REGION XVI": "NIR",  # COA 2018 transitional label for Negros Occidental/Oriental
    "REGION XVIII": "NIR",
    "NIR": "NIR",
    "NEGROS ISLAND REGION": "NIR",
    "NEGROS ISLAND REGION (NIR)": "NIR",
    "ARMM": "BARMM",
    "AUTONOMOUS REGION IN MUSLIM MINDANAO": "BARMM",
    "BARMM": "BARMM",
    "BANGSAMORO AUTONOMOUS REGION IN MUSLIM MINDANAO": "BARMM",
    "BANGSAMORO AUTONOMOUS REGION IN MUSLIM MINDANAO (BARMM)": "BARMM",
    "BG": "BARMM",
}

PROVINCE_ALIASES: Dict[str, str] = {
    "mt province": "Mountain Province",
    "mt. province": "Mountain Province",
    "mountain province": "Mountain Province",
    "compostela valley": "Davao de Oro",
    "davao de oro": "Davao de Oro",
    "north cotabato": "Cotabato",
    "cotabato": "Cotabato",
    "cotabato (north cotabato)": "Cotabato",
    "cotabato north": "Cotabato",
    "samar (western samar)": "Samar",
    "western samar": "Samar",
    "samar": "Samar",
    "northern samar": "Northern Samar",
    "nortern samar": "Northern Samar",
    "eastern samar": "Eastern Samar",
    "eartern samar": "Eastern Samar",
    "leyte": "Leyte",
    "southern leyte": "Southern Leyte",
    "davao del norte": "Davao del Norte",
    "davao del sur": "Davao del Sur",
    "davao oriental": "Davao Oriental",
    "davao occidental": "Davao Occidental",
    "zamboanga del norte": "Zamboanga del Norte",
    "zamboanga del sur": "Zamboanga del Sur",
    "zamboanga sibugay": "Zamboanga Sibugay",
    "lanao del norte": "Lanao del Norte",
    "lanao del sur": "Lanao del Sur",
    "agusan del norte": "Agusan del Norte",
    "agusan del sur": "Agusan del Sur",
    "surigao del norte": "Surigao del Norte",
    "surigao del sur": "Surigao del Sur",
    "camarines norte": "Camarines Norte",
    "camrines norte": "Camarines Norte",
    "camarines sur": "Camarines Sur",
    "ilocos norte": "Ilocos Norte",
    "ilocos sur": "Ilocos Sur",
    "mindoro occidental": "Occidental Mindoro",
    "occidental mindoro": "Occidental Mindoro",
    "occidentalmindoro": "Occidental Mindoro",
    "mindoro oriental": "Oriental Mindoro",
    "oriental mindoro": "Oriental Mindoro",
    "negros occidental": "Negros Occidental",
    "negros oriental": "Negros Oriental",
    "tawi tawi": "Tawi-Tawi",
    "tawi-tawi": "Tawi-Tawi",
    "dinagat islands": "Dinagat Islands",
    "dinagat island": "Dinagat Islands",
    "maguindanao": "Maguindanao",
    "maguindanao del norte": "Maguindanao del Norte",
    "maguindanao del sur": "Maguindanao del Sur",
    "shariff kabunsuan": "Maguindanao",
    "misamis occ.": "Misamis Occidental",
    "misamis or.": "Misamis Oriental",
    "surigao del n.": "Surigao del Norte",
    "surigao del s.": "Surigao del Sur",
    "agusan del n.": "Agusan del Norte",
    "agusan del s.": "Agusan del Sur",
    "zamboanga del n.": "Zamboanga del Norte",
    "zamboanga del s.": "Zamboanga del Sur",
    "davao del n.": "Davao del Norte",
    "davao del s.": "Davao del Sur",
}

PROVINCE_CURRENT_REGION: Dict[str, str] = {
    "Abra": "CAR", "Apayao": "CAR", "Benguet": "CAR", "Ifugao": "CAR",
    "Kalinga": "CAR", "Mountain Province": "CAR",
    "Ilocos Norte": "R01", "Ilocos Sur": "R01", "La Union": "R01", "Pangasinan": "R01",
    "Batanes": "R02", "Cagayan": "R02", "Isabela": "R02", "Nueva Vizcaya": "R02", "Quirino": "R02",
    "Aurora": "R03", "Bataan": "R03", "Bulacan": "R03", "Nueva Ecija": "R03",
    "Pampanga": "R03", "Tarlac": "R03", "Zambales": "R03",
    "Batangas": "R04A", "Cavite": "R04A", "Laguna": "R04A", "Quezon": "R04A", "Rizal": "R04A",
    "Marinduque": "R04B", "Occidental Mindoro": "R04B", "Oriental Mindoro": "R04B",
    "Palawan": "R04B", "Romblon": "R04B",
    "Albay": "R05", "Camarines Norte": "R05", "Camarines Sur": "R05",
    "Catanduanes": "R05", "Masbate": "R05", "Sorsogon": "R05",
    "Aklan": "R06", "Antique": "R06", "Capiz": "R06", "Guimaras": "R06", "Iloilo": "R06",
    "Negros Occidental": "NIR",
    "Bohol": "R07", "Cebu": "R07",
    "Negros Oriental": "NIR", "Siquijor": "NIR",
    "Biliran": "R08", "Eastern Samar": "R08", "Leyte": "R08",
    "Northern Samar": "R08", "Samar": "R08", "Southern Leyte": "R08",
    "Zamboanga del Norte": "R09", "Zamboanga del Sur": "R09", "Zamboanga Sibugay": "R09",
    "Bukidnon": "R10", "Camiguin": "R10", "Lanao del Norte": "R10",
    "Misamis Occidental": "R10", "Misamis Oriental": "R10",
    "Davao de Oro": "R11", "Davao del Norte": "R11", "Davao del Sur": "R11",
    "Davao Occidental": "R11", "Davao Oriental": "R11",
    "Cotabato": "R12", "Sarangani": "R12", "South Cotabato": "R12", "Sultan Kudarat": "R12",
    "Agusan del Norte": "R13", "Agusan del Sur": "R13", "Dinagat Islands": "R13",
    "Surigao del Norte": "R13", "Surigao del Sur": "R13",
    "Basilan": "BARMM", "Lanao del Sur": "BARMM", "Maguindanao": "BARMM",
    "Maguindanao del Norte": "BARMM", "Maguindanao del Sur": "BARMM",
    "Sulu": "BARMM", "Tawi-Tawi": "BARMM",
}

CITY_TO_PROVINCE: Dict[str, str] = {
    "baguio": "Benguet",
    "tabuk": "Kalinga",
    "batac": "Ilocos Norte",
    "laoag": "Ilocos Norte",
    "candon": "Ilocos Sur",
    "vigan": "Ilocos Sur",
    "alaminos": "Pangasinan",
    "dagupan": "Pangasinan",
    "urdaneta": "Pangasinan",
    "cauayan": "Isabela",
    "ilagan": "Isabela",
    "santiago": "Isabela",
    "tuguegarao": "Cagayan",
    "angeles": "Pampanga",
    "mabalacat": "Pampanga",
    "balanga": "Bataan",
    "cabanatuan": "Nueva Ecija",
    "gapan": "Nueva Ecija",
    "palayan": "Nueva Ecija",
    "science city of munoz": "Nueva Ecija",
    "munoz": "Nueva Ecija",
    "san jose": "Nueva Ecija",
    "malolos": "Bulacan",
    "meycauayan": "Bulacan",
    "san jose del monte": "Bulacan",
    "baliwag": "Bulacan",
    "baliuag": "Bulacan",
    "olongapo": "Zambales",
    "tarlac": "Tarlac",
    "antipolo": "Rizal",
    "bacoor": "Cavite",
    "cavite": "Cavite",
    "carmona": "Cavite",
    "dasmarinas": "Cavite",
    "general trias": "Cavite",
    "imus": "Cavite",
    "tagaytay": "Cavite",
    "trece martires": "Cavite",
    "batangas": "Batangas",
    "calaca": "Batangas",
    "lipa": "Batangas",
    "santo tomas": "Batangas",
    "sto. tomas": "Batangas",
    "tanauan": "Batangas",
    "binan": "Laguna",
    "cabuyao": "Laguna",
    "calamba": "Laguna",
    "san pablo": "Laguna",
    "san pedro": "Laguna",
    "santa rosa": "Laguna",
    "lucena": "Quezon",
    "tayabas": "Quezon",
    "calapan": "Oriental Mindoro",
    "puerto princesa": "Palawan",
    "iriga": "Camarines Sur",
    "legazpi": "Albay",
    "ligao": "Albay",
    "tabaco": "Albay",
    "masbate": "Masbate",
    "sorsogon": "Sorsogon",
    "iloilo": "Iloilo",
    "passi": "Iloilo",
    "roxas": "Capiz",
    "bago": "Negros Occidental",
    "bacolod": "Negros Occidental",
    "cadiz": "Negros Occidental",
    "escalante": "Negros Occidental",
    "himamaylan": "Negros Occidental",
    "kabankalan": "Negros Occidental",
    "la carlota": "Negros Occidental",
    "sagay": "Negros Occidental",
    "silay": "Negros Occidental",
    "sipalay": "Negros Occidental",
    "victorias": "Negros Occidental",
    "bais": "Negros Oriental",
    "bayawan": "Negros Oriental",
    "canlaon": "Negros Oriental",
    "dumaguete": "Negros Oriental",
    "guihulngan": "Negros Oriental",
    "tanjay": "Negros Oriental",
    "bogo": "Cebu",
    "carcar": "Cebu",
    "cebu": "Cebu",
    "danao": "Cebu",
    "lapu-lapu": "Cebu",
    "mandaue": "Cebu",
    "toledo": "Cebu",
    "tagbilaran": "Bohol",
    "baybay": "Leyte",
    "ormoc": "Leyte",
    "tacloban": "Leyte",
    "borongan": "Eastern Samar",
    "calbayog": "Samar",
    "catbalogan": "Samar",
    "maasin": "Southern Leyte",
    "dapitan": "Zamboanga del Norte",
    "dipolog": "Zamboanga del Norte",
    "isabela": "Basilan",
    "pagadian": "Zamboanga del Sur",
    "zamboanga": "Zamboanga del Sur",
    "cagayan de oro": "Misamis Oriental",
    "el salvador": "Misamis Oriental",
    "gingoog": "Misamis Oriental",
    "iligan": "Lanao del Norte",
    "malaybalay": "Bukidnon",
    "valencia": "Bukidnon",
    "oroquieta": "Misamis Occidental",
    "ozamiz": "Misamis Occidental",
    "ozamis": "Misamis Occidental",
    "tangub": "Misamis Occidental",
    "davao": "Davao del Sur",
    "digos": "Davao del Sur",
    "island garden city of samal": "Davao del Norte",
    "samal": "Davao del Norte",
    "panabo": "Davao del Norte",
    "tagum": "Davao del Norte",
    "mati": "Davao Oriental",
    "general santos": "South Cotabato",
    "koronadal": "South Cotabato",
    "kidapawan": "Cotabato",
    "tacurong": "Sultan Kudarat",
    "bayugan": "Agusan del Sur",
    "bislig": "Surigao del Sur",
    "butuan": "Agusan del Norte",
    "cabadbaran": "Agusan del Norte",
    "surigao": "Surigao del Norte",
    "tandag": "Surigao del Sur",
    "cotabato": "Maguindanao",
    "lamitan": "Basilan",
    "marawi": "Lanao del Sur",
}

DISAMBIG_CITY_TO_PROVINCE: Dict[Tuple[str, str], str] = {
    ("R01", "san carlos"): "Pangasinan",
    ("R06", "san carlos"): "Negros Occidental",
    ("NIR", "san carlos"): "Negros Occidental",
    ("R01", "san fernando"): "La Union",
    ("R03", "san fernando"): "Pampanga",
    ("R05", "naga"): "Camarines Sur",
    ("R07", "naga"): "Cebu",
    ("R06", "talisay"): "Negros Occidental",
    ("NIR", "talisay"): "Negros Occidental",
    ("R07", "talisay"): "Cebu",
}

LGU_NAME_FIXES: Dict[str, str] = {
    "las pinas": "Las Piñas",
    "paranaque": "Parañaque",
    "muntilupa": "Muntinlupa",
    "quezon": "Quezon City",
    "meycauyan": "Meycauayan",
    "science city of munoz": "Science City of Muñoz",
    "munoz": "Science City of Muñoz",
    "dasmarinas": "Dasmariñas",
    "binan": "Biñan",
    "los banos": "Los Baños",
    "brookespoint": "Brooke's Point",
    "brooke's point": "Brooke's Point",
    "sanjose": "San Jose",
    "sta. marcela": "Santa Marcela",
    "sta marcela": "Santa Marcela",
    "sta. cruz": "Santa Cruz",
    "sta cruz": "Santa Cruz",
    "sta. maria": "Santa Maria",
    "sta maria": "Santa Maria",
    "sta. rosa": "Santa Rosa",
    "sta rosa": "Santa Rosa",
    "sta. fe": "Santa Fe",
    "sta fe": "Santa Fe",
    "sta. ana": "Santa Ana",
    "sta ana": "Santa Ana",
    "sta. barbara": "Santa Barbara",
    "sta barbara": "Santa Barbara",
    "sta. catalina": "Santa Catalina",
    "sta catalina": "Santa Catalina",
    "sta. elena": "Santa Elena",
    "sta elena": "Santa Elena",
    "sta. ignacia": "Santa Ignacia",
    "sta ignacia": "Santa Ignacia",
    "sta. josefa": "Santa Josefa",
    "sta josefa": "Santa Josefa",
    "sta. lucia": "Santa Lucia",
    "sta lucia": "Santa Lucia",
    "sta. magdalena": "Santa Magdalena",
    "sta magdalena": "Santa Magdalena",
    "sta. margarita": "Santa Margarita",
    "sta margarita": "Santa Margarita",
    "sta. monica": "Santa Monica",
    "sta monica": "Santa Monica",
    "sta. praxedes": "Santa Praxedes",
    "sta praxedes": "Santa Praxedes",
    "sta. rita": "Santa Rita",
    "sta rita": "Santa Rita",
    "sta. teresita": "Santa Teresita",
    "sta teresita": "Santa Teresita",
    "sto. domingo": "Santo Domingo",
    "sto domingo": "Santo Domingo",
    "sto. nino": "Santo Niño",
    "sto nino": "Santo Niño",
    "santo nino": "Santo Niño",
    "sto. tomas": "Santo Tomas",
    "sto tomas": "Santo Tomas",
    "gen. emilio aguinaldo": "General Emilio Aguinaldo",
    "gen. mariano alvarez": "General Mariano Alvarez",
    "gen. nakar": "General Nakar",
    "gen. luna": "General Luna",
    "gen. mamerto natividad": "General Mamerto Natividad",
    "gen. tinio": "General Tinio",
    "gen. trias": "General Trias",
    "gen. macarthur": "General MacArthur",
    "gen. s. k. pendatun": "General Salipada K. Pendatun",
    "gen. salipada k. pendatun": "General Salipada K. Pendatun",
    "gen. santos": "General Santos",
    "island garden city of samal": "Island Garden City of Samal",
    "igacos": "Island Garden City of Samal",
    "ozamis": "Ozamiz",
    "baliuag": "Baliwag",
    "compostela valley": "Davao de Oro",
    "north cotabato": "Cotabato",
    "tawi tawi": "Tawi-Tawi",
    "pilar - camotes": "Pilar",
    "rizal - liwan": "Rizal",
    "dona remedios trinidad": "Doña Remedios Trinidad",
    "peñarrubia": "Peñarrubia",
    "penarrubia": "Peñarrubia",
    "cagayan de oro": "Cagayan de Oro",
    "san remegio": "San Remigio",
    "caltrava": "Calatrava",
}


def strip_accents(s: str) -> str:
    nfkd = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_space(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    s = s.replace("\u00ad", "-").replace("\u2013", "-").replace("\u2014", "-")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def normalize_region_header(raw_line: str) -> Optional[str]:
    s = normalize_space(raw_line)
    s_clean = re.sub(r"\s*\(.*?\)\s*$", "", s).strip()
    for candidate in (s.upper(), s_clean.upper()):
        if candidate in REGION_ALIASES:
            return REGION_ALIASES[candidate]
    u = s.upper()
    if u.startswith("REGION ") or u in ("NCR", "CAR", "ARMM", "BARMM", "BG", "NIR", "CARAGA"):
        u2 = re.sub(r"\s*[-:]\s*.*$", "", u).strip()
        if u2 in REGION_ALIASES:
            return REGION_ALIASES[u2]
    return None


def normalize_province_name(raw_prov: str) -> str:
    s = normalize_space(raw_prov)
    key = strip_accents(s).lower()
    key = re.sub(r"\s+", " ", key).strip()
    if key in PROVINCE_ALIASES:
        return PROVINCE_ALIASES[key]
    if s.isupper():
        s = s.title()
        s = re.sub(r"\bDel\b", "del", s)
        s = re.sub(r"\bDe\b", "de", s)
        key2 = strip_accents(s).lower()
        if key2 in PROVINCE_ALIASES:
            return PROVINCE_ALIASES[key2]
    s = re.sub(r"\bDel\b", "del", s)
    s = re.sub(r"\bDe\b", "de", s)
    return s


def clean_lgu_raw_name(raw_name: str) -> str:
    s = normalize_space(raw_name)
    s = re.sub(r"^\d{1,3}\.?\s+", "", s)
    s = re.sub(r"\s*\*+$", "", s).strip()
    return s


def canonicalize_lgu_name(raw_name: str, lgu_type: str, region_code: str) -> str:
    s = clean_lgu_raw_name(raw_name)
    if lgu_type == "regional_gov":
        return "Bangsamoro Government"
    if lgu_type == "component_unit":
        return s

    base = s
    if lgu_type == "city":
        if re.match(r"^City of\s+", base, re.I):
            base = re.sub(r"^City of\s+", "", base, flags=re.I).strip()
        if re.search(r"\s+City$", base, re.I) and not re.match(r"^Quezon City$", base, re.I):
            base = re.sub(r"\s+City$", "", base, flags=re.I).strip()
    elif lgu_type == "municipality":
        if re.match(r"^Municipality of\s+", base, re.I):
            base = re.sub(r"^Municipality of\s+", "", base, flags=re.I).strip()
    elif lgu_type == "province":
        if re.match(r"^Province of\s+", base, re.I):
            base = re.sub(r"^Province of\s+", "", base, flags=re.I).strip()
        return normalize_province_name(base)

    key = strip_accents(base).lower()
    if lgu_type == "city" and key == "quezon" and region_code == "NCR":
        return "Quezon City"
    if key in LGU_NAME_FIXES:
        fixed = LGU_NAME_FIXES[key]
        if lgu_type == "municipality" and fixed == "Quezon City":
            return "Quezon"
        return fixed

    base = re.sub(r"\bDel\b", "del", base)
    base = re.sub(r"\bDe\b", "de", base)
    return base


def resolve_city_province(canonical_city: str, reported_region: str, parsed_province: str) -> str:
    if reported_region == "NCR":
        return ""
    if parsed_province:
        return normalize_province_name(parsed_province)
    key = strip_accents(canonical_city).lower()
    if (reported_region, key) in DISAMBIG_CITY_TO_PROVINCE:
        return DISAMBIG_CITY_TO_PROVINCE[(reported_region, key)]
    if key in CITY_TO_PROVINCE:
        return CITY_TO_PROVINCE[key]
    return ""


def resolve_canonical_region(
    reported_region: str,
    lgu_type: str,
    province_name: str,
    canonical_name: str,
) -> str:
    if lgu_type == "province" and canonical_name in PROVINCE_CURRENT_REGION:
        return PROVINCE_CURRENT_REGION[canonical_name]
    if province_name and province_name in PROVINCE_CURRENT_REGION:
        return PROVINCE_CURRENT_REGION[province_name]
    if reported_region == "R04":
        return "R04A"
    return reported_region


# ---------------------------------------------------------------------------
# Numeric token parser (right-to-left over pdftotext -layout lines)
# ---------------------------------------------------------------------------

TOKEN_RE = re.compile(
    r"^(?:\(\s*[\d,]+(?:\.\d+)?\s*\)|-?[\d,]+(?:\.\d+)?|-)$"
)


def parse_number_token(tok: str) -> Optional[float]:
    tok = tok.strip()
    if tok == "-" or tok == "":
        return None
    neg = False
    if tok.startswith("(") and tok.endswith(")"):
        neg = True
        tok = tok[1:-1].strip()
    tok = tok.replace(",", "")
    val = float(tok)
    return -val if neg else val


def split_label_and_tokens(line: str, expected_cols: int) -> Tuple[str, List[str]]:
    s = line.replace("\u00ad", "-").replace("\u2013", "-").replace("\u2014", "-").strip()
    if not s:
        return "", []
    # Normalize common PDF number formatting quirks in 2008-2010 reports
    s = re.sub(r"\bNo\s+data\b", "-", s, flags=re.I)
    s = re.sub(r"(?<!\w)[P₱](?=\d)", "", s)
    s = re.sub(r"(\d)\.(\d{3}),", r"\1,\2,", s)
    s = re.sub(r"\(\s+([\d,\.]+)\s+\)", r"(\1)", s)
    parts = s.split()
    tokens: List[str] = []
    idx = len(parts) - 1
    while idx >= 0 and len(tokens) < expected_cols:
        p = parts[idx]
        if TOKEN_RE.match(p):
            tokens.append(p)
            idx -= 1
        else:
            break
    tokens.reverse()
    label = " ".join(parts[: idx + 1]).strip()
    return label, tokens


# ---------------------------------------------------------------------------
# Sequential section-based page extraction (handles 2008-2025 continuation pages)
# ---------------------------------------------------------------------------

def extract_pdf_pages(zip_path: Path, member: str) -> List[str]:
    with zipfile.ZipFile(zip_path) as z:
        data = z.read(member)
    proc = subprocess.run(
        ["pdftotext", "-layout", "-", "-"],
        input=data,
        capture_output=True,
        check=True,
    )
    return proc.stdout.decode("utf-8", errors="replace").split("\x0c")


def detect_section_start(page_text: str) -> Optional[str]:
    """
    Detect if this page starts (or clearly titles) a Financial Profile table section.
    Excludes Excerpts, Audit Findings, Top 20 highlights, and Submission summary tables.
    """
    lines = [normalize_space(l) for l in page_text.splitlines()[:14] if l.strip()]
    if not lines:
        return None
    header_upper = " | ".join(lines[:10]).upper()

    # Must not be narrative excerpts / audit findings / highlights
    exclude_markers = (
        "EXCERPTS",
        "B. FINANCIAL PROFILE",
        "RESULTS OF AUDIT",
        "AUDIT FINDINGS",
        "TOP 20",
        "TOP TEN",
        "SUBMISSION OF",
        "TABLE OF CONTENTS",
        "SCHEDULE OF LOANS",
        "LIST OF LOANS",
    )
    if any(m in header_upper for m in exclude_markers):
        return None

    if "FINANCIAL PROFILE" not in header_upper:
        return None
    if "ASSETS" not in header_upper and "FINANCIAL CONDITION" not in header_upper and "FINANCIAL POSITION" not in header_upper:
        return None

    title_blob = " ".join(lines[:6]).upper()
    if "BARANGAY" in title_blob:
        return "barangay"
    if "PROVINCE" in title_blob:
        return "province"
    if "CITIES" in title_blob or "CITY" in title_blob:
        return "city"
    if "MUNICIPALIT" in title_blob:
        return "municipality"
    return None


def is_non_table_section_break(page_text: str) -> bool:
    lines = [normalize_space(l) for l in page_text.splitlines()[:10] if l.strip()]
    if not lines:
        return True
    head = " ".join(lines[:6]).upper()
    stop_markers = (
        "COMMON AUDIT",
        "AUDIT FINDINGS",
        "SUMMARY OF ANNUAL AUDIT",
        "SUMMARY OF AUDIT",
        "EXCERPTS FROM",
        "PART IV",
        "PART V",
        "PART VI",
        "PART VII",
        "PART VIII",
        "PART X",
        "CREDIT FINANCING",
        "LIST OF LOANS",
        "SCHEDULE OF LOANS",
        "SIGNIFICANT ACCOMPLISHMENTS",
        "ANNEX",
    )
    if any(m in head for m in stop_markers):
        return True
    # Divider page (e.g. "Cities" alone on page, or "6. EXCERPTS...")
    if len(lines) <= 4 and "FINANCIAL" not in head and "ASSETS" not in head:
        return True
    return False


def extract_profile_sections(pages: List[str]) -> Dict[str, List[Tuple[int, str]]]:
    """
    Sequentially group Financial Profile table pages into buckets by table type.
    Handles continuation pages that omit title or column sub-headers (2009, 2010, 2011, 2012, 2013).
    """
    buckets: Dict[str, List[Tuple[int, str]]] = defaultdict(list)
    active_type: Optional[str] = None

    for idx, ptext in enumerate(pages, 1):
        start_type = detect_section_start(ptext)
        if start_type is not None:
            active_type = start_type
            buckets[active_type].append((idx, ptext))
            if re.search(r"\bGRAND\s*TOTAL\b", ptext, re.I):
                active_type = None
            continue

        if active_type is not None:
            if is_non_table_section_break(ptext):
                active_type = None
                continue
            # Continuation page check: should have either Financial Condition/Position/Assets/Sub-total/Regional Total
            head_u = " ".join(ptext.splitlines()[:10]).upper()
            has_table_clues = any(
                k in head_u
                for k in ("FINANCIAL CONDITION", "FINANCIAL POSITION", "FINANCIAL PERFORMANCE", "ASSETS", "LIABILITIES", "REGION")
            ) or bool(re.search(r"(Sub-?Total|Regional Total|GRAND\s*TOTAL)", ptext, re.I))
            if has_table_clues:
                buckets[active_type].append((idx, ptext))
                if re.search(r"\bGRAND\s*TOTAL\b", ptext, re.I):
                    active_type = None
            else:
                active_type = None

    return buckets


def detect_page_scale(page_text: str, default_scale: int) -> Tuple[int, str]:
    head = "\n".join(page_text.splitlines()[:10]).lower()
    if "thousand peso" in head:
        return 1000, "thousand_pesos"
    if default_scale == 1:
        return 1, "exact_pesos"
    return default_scale, "thousand_pesos" if default_scale == 1000 else "exact_pesos"


# ---------------------------------------------------------------------------
# Line cleaning & header filtering
# ---------------------------------------------------------------------------

def is_footnote_or_page_num(line: str) -> bool:
    s = normalize_space(line)
    if not s:
        return True
    if re.match(r"^(?:Page\s*)?\d+(?:\s+\d+)?$", s, re.I):
        return True
    if s.startswith("*") or s.startswith("Note:") or s.startswith("Source:"):
        return True
    if re.match(r"^[12]\s+(?:Revenue|Expenses)\s+data\s+includes", s, re.I):
        return True
    if "Differences in figures" in s or "due to rounding" in s:
        return True
    return False


HEADER_PHRASES = (
    "REPUBLIC OF THE PHILIPPINES",
    "FINANCIAL PROFILE",
    "CALENDAR YEAR",
    "IN THOUSAND PESOS",
    "FINANCIAL POSITION",
    "FINANCIAL CONDITION",
    "FINANCIAL PERFORMANCE",
    "CASH POSITION",
    "ASSETS LIABILITIES",
    "NET FINANCIAL",
    "NET OTHER NON-",
    "NET CASH PROVIDED",
    "NET CASH",
    "SURPLUS",
    "CASH BAL.",
    "CASH BALANCE",
    "PROVIDED BY",
    "(USED IN)",
    "(USED)",
    "TOTAL NO. OF",
    "NO. OF BARANGAYS",
    "CITIES/MUNICIPALITIES",
    "BARANGAYS WITH FS",
    "OPERATING INCOME",
    "BEGINNING BALANCE",
    "ENDING BALANCE",
    "ASSISTANCE/",
    "SUBSIDY",
    "INCOME(LOSSES)",
    "INCOME/(LOSSES)",
    "(DEFICIT)",
    "(LOSS)",
    "EXPENSES",
    "REVENUE",
)

HEADER_EXACT = {
    "REGION", "PROVINCES", "CITIES", "MUNICIPALITIES", "WITH FS",
    "BAL. END", "BAL. BEG.", "BEG.", "END", "(USED)", "(USED IN)",
    "PROVIDED", "NET CASH", "NET INCOME", "CASH", "BALANCE",
    "ASSETS", "LIABILITIES", "EQUITY", "INCOME", "BARANGAYS",
}


def is_header_line(line: str) -> bool:
    u = normalize_space(line).upper()
    if any(p in u for p in HEADER_PHRASES):
        return True
    if u in HEADER_EXACT:
        return True
    return False


def scrub_2016_barangay_watermark(raw_line: str, past_ncr: bool) -> str:
    """
    2016_Volume_I.pdf Barangay pages contain a floating PDF box 'NATIONAL CAPITAL REGION (NCR)'
    that overlaps Region VI/VII/etc. lines (e.g., 'NATIONAL49,266', 'CAPITAL REGION (NCR)').
    """
    s = raw_line
    if not past_ncr:
        return s
    # Remove embedded floating fragments
    s = re.sub(r"NATIONAL\s+CAPITAL\s+REGION\s*\(NCR\)", "", s, flags=re.I)
    s = re.sub(r"CAPITAL\s+REGION\s*\(NCR\)", "", s, flags=re.I)
    s = re.sub(r"NATIONAL\s+CAPITAL\b", "", s, flags=re.I)
    s = re.sub(r"\bREGION\s*\(NCR\)", "", s, flags=re.I)
    s = re.sub(r"\bNATIONAL(?=\d)", "", s, flags=re.I)
    return s


def fix_2021_city_p120(page_text: str) -> str:
    """
    In COA's published 2021_Volume_I.pdf p.120, the Region XII/XIII/BARMM city labels
    were shifted relative to their numeric rows (R12 Sub-total lacked numbers and BARMM's
    Cotabato City label was omitted, shifting numbers onto REGION XIII and BARMM headers).
    Re-align the 16 lines so each city and Sub-total matches its verified 2021 figures.
    """
    lines = page_text.splitlines()
    # Extract the numeric tails from the 17 data-bearing lines (from Cotabato down to Sub-total 11,271,664)
    in_r12 = False
    ordered_num_tails: List[str] = []
    start_idx = None
    end_idx = None
    for i, raw in enumerate(lines):
        s = normalize_space(raw)
        if s == "REGION XII":
            in_r12 = True
            start_idx = i
            continue
        if in_r12:
            if s.startswith("GRAND TOTAL"):
                end_idx = i
                break
            _, toks = split_label_and_tokens(raw, 10)
            if len(toks) == 10:
                ordered_num_tails.append("   ".join(toks))

    if start_idx is None or end_idx is None or len(ordered_num_tails) != 17:
        return page_text

    # Verified order of the 17 numeric rows in COA 2021 p.120:
    # 0-3: General Santos, Kidapawan, Koronadal, Tacurong; 4: R12 Sub-total (16,202,719)
    # 5-10: Bayugan, Bislig, Butuan, Cabadbaran, Surigao, Tandag; 11: R13 Sub-total (25,937,099)
    # 12-15: Cotabato, Isabela, Lamitan, Marawi; 16: BARMM Sub-total (11,271,664)
    realigned = [
        "        REGION XII",
        f"             General Santos        {ordered_num_tails[0]}",
        f"             Kidapawan             {ordered_num_tails[1]}",
        f"             Koronadal             {ordered_num_tails[2]}",
        f"             Tacurong              {ordered_num_tails[3]}",
        f"        Sub-total                  {ordered_num_tails[4]}",
        "        REGION XIII",
        f"             Bayugan               {ordered_num_tails[5]}",
        f"             Bislig                {ordered_num_tails[6]}",
        f"             Butuan                {ordered_num_tails[7]}",
        f"             Cabadbaran            {ordered_num_tails[8]}",
        f"             Surigao               {ordered_num_tails[9]}",
        f"             Tandag                {ordered_num_tails[10]}",
        f"        Sub-total                  {ordered_num_tails[11]}",
        "        BARMM",
        f"             Cotabato              {ordered_num_tails[12]}",
        f"             Isabela               {ordered_num_tails[13]}",
        f"             Lamitan               {ordered_num_tails[14]}",
        f"             Marawi                {ordered_num_tails[15]}",
        f"        Sub-total                  {ordered_num_tails[16]}",
    ]
    new_lines = lines[:start_idx] + realigned + lines[end_idx:]
    return "\n".join(new_lines)


# ---------------------------------------------------------------------------
# LGU Table Parser (Provinces, Cities, Municipalities)
# ---------------------------------------------------------------------------

def parse_lgu_table_pages(
    pages: List[Tuple[int, str]],
    fiscal_year: int,
    table_type: str,
    accounting_standard: str,
    default_scale: int,
    expected_cols: int,
    source_file: str,
) -> Tuple[List[dict], List[dict], List[dict]]:
    lgu_rows: List[dict] = []
    summary_rows: List[dict] = []
    unparsed: List[dict] = []

    current_region: Optional[str] = None
    current_province: str = ""
    in_component_units: bool = False
    pending_label: str = ""
    pending_split_row: Optional[Tuple[str, List[str]]] = None

    for page_num, page_text in pages:
        if fiscal_year == 2021 and table_type == "city" and page_num == 120:
            page_text = fix_2021_city_p120(page_text)
        scale_factor, reported_unit = detect_page_scale(page_text, default_scale)
        for raw_line in page_text.splitlines():
            s = normalize_space(raw_line)
            if not s or is_footnote_or_page_num(s) or is_header_line(s):
                continue

            label, tokens = split_label_and_tokens(raw_line, expected_cols)

            # Recombine split row (e.g. 2016 Donsol, 2019 Palawan, 2025 Zamboanga del Sur)
            # where line 1 has label + k tokens and line 2 has no label + (expected_cols - k) tokens
            if pending_split_row is not None:
                prev_label, prev_tokens = pending_split_row
                if not label and len(prev_tokens) + len(tokens) == expected_cols:
                    label = prev_label
                    tokens = prev_tokens + tokens
                    pending_split_row = None
                else:
                    # Flush previous unmerged partial row to unparsed
                    unparsed.append({
                        "fiscal_year": fiscal_year,
                        "table_type": table_type,
                        "page": page_num,
                        "line": f"{prev_label} {' '.join(prev_tokens)}".strip(),
                        "tokens": len(prev_tokens),
                        "expected": expected_cols,
                    })
                    pending_split_row = None

            label_no_count = re.sub(r"^\d+\s+", "", label).strip()
            label_u = label_no_count.upper()

            is_grand_total = label_u in ("GRAND TOTAL", "GRANDTOTAL")
            is_reg_total = label_u in ("REGIONAL TOTAL", "TOTAL")
            is_subtotal = label_u in ("SUB-TOTAL", "SUBTOTAL", "SUB TOTAL")

            if (is_grand_total or is_reg_total or is_subtotal) and len(tokens) == expected_cols:
                vals = parse_lgu_numeric_vector(tokens, expected_cols, scale_factor)
                total_level = (
                    "grand_total" if is_grand_total
                    else ("regional_total" if (is_reg_total or table_type in ("province", "city")) else "province_subtotal")
                )
                summary_rows.append({
                    "fiscal_year": fiscal_year,
                    "table_type": table_type,
                    "total_level": total_level,
                    "region_code": None if is_grand_total else current_region,
                    "province_name": current_province if total_level == "province_subtotal" else "",
                    **vals,
                    "source_file": source_file,
                    "source_page": page_num,
                })
                in_component_units = False
                pending_label = ""
                continue

            # Handle stray '-' on a province header line (e.g. 2011 p.253 "Cavite    -")
            if (
                (table_type == "municipality" or (table_type == "city" and fiscal_year == 2011))
                and len(tokens) == 1
                and tokens[0] == "-"
                and label
                and not re.match(r"^\d+\.?\s+", label)
            ):
                prov_cand = normalize_province_name(label)
                if prov_cand in PROVINCE_CURRENT_REGION or strip_accents(label).lower() in PROVINCE_ALIASES:
                    current_province = prov_cand
                    pending_label = ""
                    continue

            # Handle all-dash unsubmitted rows with fewer than expected_cols dashes (e.g. 2010 Maguindanao 7 dashes, 2019 El Nido 1 dash)
            if 1 <= len(tokens) < expected_cols and label and all(t == "-" for t in tokens):
                if not (is_grand_total or is_reg_total or is_subtotal):
                    tokens = ["-"] * expected_cols

            if len(tokens) < expected_cols:
                reg = normalize_region_header(s)
                if reg is not None:
                    current_region = reg
                    current_province = ""
                    in_component_units = False
                    pending_label = ""
                    continue

                if re.match(r"^Component\s+Units?$", s, re.I):
                    in_component_units = True
                    pending_label = ""
                    continue

                # In municipality tables or 2011 cities, standalone text without leading number is Province header
                if (table_type == "municipality" or (table_type == "city" and fiscal_year == 2011)) and len(tokens) == 0:
                    if not re.match(r"^\d+\.?\s+", s):
                        prov_norm = normalize_province_name(s)
                        if prov_norm in PROVINCE_CURRENT_REGION or strip_accents(s).lower() in PROVINCE_ALIASES:
                            current_province = prov_norm
                            pending_label = ""
                            continue
                        if pending_label == "":
                            current_province = prov_norm
                        else:
                            pending_label = f"{pending_label} {s}".strip()
                        continue

                if len(tokens) == 0 and not re.match(r"^(Sub-?total|Total|Grand)", s, re.I):
                    pending_label = f"{pending_label} {s}".strip()
                    continue

                # Hold partial numeric row (with label) in case cash columns wrapped to next line
                if label and 1 <= len(tokens) < expected_cols:
                    pending_split_row = (f"{pending_label} {label}".strip() if pending_label else label, tokens)
                    pending_label = ""
                    continue

                unparsed.append({
                    "fiscal_year": fiscal_year,
                    "table_type": table_type,
                    "page": page_num,
                    "line": s,
                    "tokens": len(tokens),
                    "expected": expected_cols,
                })
                pending_label = ""
                continue

            # Full data row
            full_label = f"{pending_label} {label}".strip() if pending_label else label
            pending_label = ""

            if re.match(r"^(Grand\s*Total|Regional\s*Total|Sub-?\s*Total|Total)$", re.sub(r"^\d+\s+", "", full_label), re.I):
                continue
            if not full_label:
                unparsed.append({
                    "fiscal_year": fiscal_year,
                    "table_type": table_type,
                    "page": page_num,
                    "line": s,
                    "reason": "empty_label",
                })
                continue

            row_lgu_type = table_type
            if in_component_units:
                row_lgu_type = "component_unit"
            elif "BANGSAMORO GOVERNMENT" in full_label.upper():
                row_lgu_type = "regional_gov"

            reported_reg = current_region or "BARMM"
            raw_name = clean_lgu_raw_name(full_label)
            canon_name = canonicalize_lgu_name(raw_name, row_lgu_type, reported_reg)

            if row_lgu_type == "province":
                prov_name = ""
            elif row_lgu_type == "city":
                prov_name = resolve_city_province(canon_name, reported_reg, current_province)
            elif row_lgu_type == "component_unit":
                # Tag La Union Medical Center (under provinces) vs city component units
                prov_name = "La Union" if "LA UNION" in canon_name.upper() else current_province
            else:
                prov_name = current_province

            canon_reg = resolve_canonical_region(reported_reg, row_lgu_type, prov_name, canon_name)
            vals = parse_lgu_numeric_vector(tokens, expected_cols, scale_factor)

            all_dashes = all(t == "-" for t in tokens)
            has_fs = 0 if all_dashes else 1

            eq_diff = None
            sur_diff = None
            cash_diff = None
            if has_fs:
                if vals["assets_php"] is not None and vals["liabilities_php"] is not None and vals["equity_php"] is not None:
                    eq_diff = round(vals["assets_php"] - vals["liabilities_php"] - vals["equity_php"], 2)
                if vals["revenue_php"] is not None and vals["expenses_php"] is not None and vals["surplus_deficit_php"] is not None:
                    sub = vals["net_financial_assistance_subsidy_php"] or 0.0
                    other = vals["net_other_non_operating_income_php"] or 0.0
                    sur_diff = round((vals["revenue_php"] - vals["expenses_php"] + sub + other) - vals["surplus_deficit_php"], 2)
                if vals["cash_beginning_php"] is not None and vals["net_cash_flow_php"] is not None and vals["cash_ending_php"] is not None:
                    cash_diff = round((vals["cash_beginning_php"] + vals["net_cash_flow_php"]) - vals["cash_ending_php"], 2)

            lgu_rows.append({
                "fiscal_year": fiscal_year,
                "lgu_type": row_lgu_type,
                "parent_table_type": table_type,
                "reported_region_code": reported_reg,
                "canonical_region_code": canon_reg,
                "province_name": prov_name,
                "raw_province": current_province,
                "raw_lgu_name": raw_name,
                "canonical_name": canon_name,
                "accounting_standard": accounting_standard,
                "reported_unit": reported_unit,
                "scale_factor": scale_factor,
                "revenue_includes_transfers": 1 if expected_cols == 9 else 0,
                "has_submitted_fs": has_fs,
                **vals,
                "equity_check_diff_php": eq_diff,
                "surplus_check_diff_php": sur_diff,
                "cash_check_diff_php": cash_diff,
                "source_file": source_file,
                "source_page": page_num,
            })

    return lgu_rows, summary_rows, unparsed


def parse_lgu_numeric_vector(tokens: List[str], expected_cols: int, scale_factor: int) -> dict:
    all_dash = all(t == "-" for t in tokens)

    def val(idx: int) -> Optional[float]:
        if all_dash:
            return None
        v = parse_number_token(tokens[idx])
        if v is None:
            return 0.0
        return round(v * scale_factor, 2)

    if expected_cols == 9:
        return {
            "assets_php": val(0),
            "liabilities_php": val(1),
            "equity_php": val(2),
            "revenue_php": val(3),
            "expenses_php": val(4),
            "net_financial_assistance_subsidy_php": None,
            "net_other_non_operating_income_php": None,
            "surplus_deficit_php": val(5),
            "cash_beginning_php": val(6),
            "net_cash_flow_php": val(7),
            "cash_ending_php": val(8),
        }
    elif expected_cols == 10:
        return {
            "assets_php": val(0),
            "liabilities_php": val(1),
            "equity_php": val(2),
            "revenue_php": val(3),
            "expenses_php": val(4),
            "net_financial_assistance_subsidy_php": val(5),
            "net_other_non_operating_income_php": None,
            "surplus_deficit_php": val(6),
            "cash_beginning_php": val(7),
            "net_cash_flow_php": val(8),
            "cash_ending_php": val(9),
        }
    elif expected_cols == 11:
        return {
            "assets_php": val(0),
            "liabilities_php": val(1),
            "equity_php": val(2),
            "revenue_php": val(3),
            "expenses_php": val(4),
            "net_financial_assistance_subsidy_php": val(5),
            "net_other_non_operating_income_php": val(6),
            "surplus_deficit_php": val(7),
            "cash_beginning_php": val(8),
            "net_cash_flow_php": val(9),
            "cash_ending_php": val(10),
        }
    raise ValueError(f"Unsupported expected_cols={expected_cols}")


# ---------------------------------------------------------------------------
# Barangay Table Parser
# ---------------------------------------------------------------------------

def parse_barangay_table_pages(
    pages: List[Tuple[int, str]],
    fiscal_year: int,
    accounting_standard: str,
    default_scale: int,
    expected_cols: int,
    source_file: str,
) -> Tuple[List[dict], List[dict], List[dict]]:
    brgy_rows: List[dict] = []
    summary_rows: List[dict] = []
    unparsed: List[dict] = []

    current_region: Optional[str] = None
    current_province: str = ""
    pending_label: str = ""
    pending_index_and_total: Optional[str] = None
    past_ncr: bool = False

    for page_num, page_text in pages:
        scale_factor, reported_unit = detect_page_scale(page_text, default_scale)
        for raw_line in page_text.splitlines():
            if fiscal_year == 2016:
                raw_line = scrub_2016_barangay_watermark(raw_line, past_ncr)
            s = normalize_space(raw_line)
            if not s or is_footnote_or_page_num(s) or is_header_line(s):
                continue

            # Handle split row where index + total_barangays appeared alone on previous line (e.g. "1  22")
            if pending_index_and_total is not None:
                m_prev = re.match(r"^(\d+)\s+(\d+)$", pending_index_and_total)
                if m_prev and not re.match(r"^\d+\s+", s):
                    # Merge: put pending_index_and_total right after the LGU label? No: put idx before label and total_brgy before tokens
                    idx_tok, tot_tok = m_prev.groups()
                    lbl_cur, toks_cur = split_label_and_tokens(raw_line, expected_cols)
                    if lbl_cur and len(toks_cur) == expected_cols - 1:
                        raw_line = f"{idx_tok} {lbl_cur}   {tot_tok}   {'  '.join(toks_cur)}"
                        s = normalize_space(raw_line)
                pending_index_and_total = None

            if fiscal_year == 2016 and re.match(r"^\d{1,2}\s+\d{1,3}$", s):
                pending_index_and_total = s
                continue

            label, tokens = split_label_and_tokens(raw_line, expected_cols)
            label_no_count = re.sub(r"^\d+\.?\s+", "", label).strip()
            label_u = label_no_count.upper()

            is_grand_total = label_u in ("GRAND TOTAL", "GRANDTOTAL")
            is_reg_total = label_u in ("REGIONAL TOTAL", "TOTAL")
            is_subtotal = label_u in ("SUB-TOTAL", "SUBTOTAL", "SUB TOTAL")

            if (is_grand_total or is_reg_total or is_subtotal) and len(tokens) == expected_cols:
                vals = parse_barangay_numeric_vector(tokens, expected_cols, scale_factor)
                total_level = (
                    "grand_total" if is_grand_total
                    else ("regional_total" if is_reg_total else "province_subtotal")
                )
                summary_rows.append({
                    "fiscal_year": fiscal_year,
                    "table_type": "barangay",
                    "total_level": total_level,
                    "region_code": None if is_grand_total else current_region,
                    "province_name": current_province if total_level == "province_subtotal" else "",
                    **vals,
                    "cash_beginning_php": None,
                    "net_cash_flow_php": None,
                    "cash_ending_php": None,
                    "net_financial_assistance_subsidy_php": None,
                    "net_other_non_operating_income_php": None,
                    "source_file": source_file,
                    "source_page": page_num,
                })
                pending_label = ""
                continue

            # Normalize 0-submission rows in Barangay tables:
            # Case A: 7 tokens where with_fs is blank and 6 financials are '-'
            if expected_cols == 8 and len(tokens) == 7 and all(t == "-" for t in tokens[1:]):
                tokens = [tokens[0], "0", *tokens[1:]]
            # Case B: 1 or 2 tokens (total_barangays, optional '-') on a numbered/City row where financials are blank
            elif (
                expected_cols == 8
                and len(tokens) in (1, 2)
                and label
                and (re.match(r"^\d+\.?\s+", label) or "CITY" in label.upper())
                and re.match(r"^\d+$", tokens[0])
                and (len(tokens) == 1 or tokens[1] in ("-", "0"))
            ):
                tokens = [tokens[0], "0", "-", "-", "-", "-", "-", "-"]
            # Case C: 2010 barangays (expected_cols=7) all-dash rows with 2..6 dashes
            elif (
                expected_cols == 7
                and 2 <= len(tokens) < 7
                and label
                and not (is_grand_total or is_reg_total or is_subtotal)
                and all(t == "-" for t in tokens)
            ):
                tokens = ["0", "-", "-", "-", "-", "-", "-"]

            if len(tokens) < expected_cols:
                reg = normalize_region_header(s)
                if reg is not None:
                    current_region = reg
                    if reg != "NCR":
                        past_ncr = True
                    current_province = ""
                    pending_label = ""
                    continue

                if len(tokens) == 0:
                    # 2010 barangays: unsubmitted row with no numbers at all (e.g. "6 Quezon City")
                    if re.match(r"^\d+\.?\s+", s) and fiscal_year == 2010:
                        raw_name = clean_lgu_raw_name(s)
                        reported_reg = current_region or "NCR"
                        prov_name = "" if reported_reg == "NCR" else current_province
                        canon_reg = resolve_canonical_region(reported_reg, "municipality", prov_name, raw_name)
                        brgy_rows.append({
                            "fiscal_year": fiscal_year,
                            "reported_region_code": reported_reg,
                            "canonical_region_code": canon_reg,
                            "province_name": prov_name,
                            "raw_lgu_name": raw_name,
                            "canonical_name": raw_name,
                            "accounting_standard": accounting_standard,
                            "reported_unit": reported_unit,
                            "scale_factor": scale_factor,
                            "total_barangays": None,
                            "barangays_with_fs": 0,
                            "submission_rate_pct": None,
                            "assets_php": None,
                            "liabilities_php": None,
                            "equity_php": None,
                            "revenue_php": None,
                            "expenses_php": None,
                            "surplus_deficit_php": None,
                            "equity_check_diff_php": None,
                            "surplus_check_diff_php": None,
                            "source_file": source_file,
                            "source_page": page_num,
                        })
                        pending_label = ""
                        continue

                    if not re.match(r"^\d+\.?\s+", s):
                        prov_norm = normalize_province_name(s)
                        if prov_norm in PROVINCE_CURRENT_REGION or strip_accents(s).lower() in PROVINCE_ALIASES:
                            current_province = prov_norm
                            pending_label = ""
                            continue
                        if pending_label == "":
                            current_province = prov_norm
                        else:
                            pending_label = f"{pending_label} {s}".strip()
                        continue

                if len(tokens) == 0:
                    pending_label = f"{pending_label} {s}".strip()
                    continue

                unparsed.append({
                    "fiscal_year": fiscal_year,
                    "table_type": "barangay",
                    "page": page_num,
                    "line": s,
                    "tokens": len(tokens),
                    "expected": expected_cols,
                })
                pending_label = ""
                continue

            full_label = f"{pending_label} {label}".strip() if pending_label else label
            pending_label = ""
            if not full_label:
                continue

            reported_reg = current_region or "NCR"
            raw_name = clean_lgu_raw_name(full_label)
            prov_name = "" if reported_reg == "NCR" else current_province
            canon_reg = resolve_canonical_region(reported_reg, "municipality", prov_name, raw_name)
            vals = parse_barangay_numeric_vector(tokens, expected_cols, scale_factor)

            tot_b = vals["total_barangays"]
            with_fs = vals["barangays_with_fs"]
            sub_rate = round(100.0 * with_fs / tot_b, 2) if (tot_b and with_fs is not None) else None

            eq_diff = None
            sur_diff = None
            if vals["assets_php"] is not None and vals["liabilities_php"] is not None and vals["equity_php"] is not None:
                eq_diff = round(vals["assets_php"] - vals["liabilities_php"] - vals["equity_php"], 2)
            if vals["revenue_php"] is not None and vals["expenses_php"] is not None and vals["surplus_deficit_php"] is not None:
                sur_diff = round((vals["revenue_php"] - vals["expenses_php"]) - vals["surplus_deficit_php"], 2)

            brgy_rows.append({
                "fiscal_year": fiscal_year,
                "reported_region_code": reported_reg,
                "canonical_region_code": canon_reg,
                "province_name": prov_name,
                "raw_lgu_name": raw_name,
                "canonical_name": raw_name,
                "accounting_standard": accounting_standard,
                "reported_unit": reported_unit,
                "scale_factor": scale_factor,
                **vals,
                "submission_rate_pct": sub_rate,
                "equity_check_diff_php": eq_diff,
                "surplus_check_diff_php": sur_diff,
                "source_file": source_file,
                "source_page": page_num,
            })

    return brgy_rows, summary_rows, unparsed


def parse_barangay_numeric_vector(tokens: List[str], expected_cols: int, scale_factor: int) -> dict:
    if expected_cols == 7:
        with_fs_tok = tokens[0]
        fin_tokens = tokens[1:]
        tot_b = None
    else:
        tot_tok = tokens[0]
        with_fs_tok = tokens[1]
        fin_tokens = tokens[2:]
        t_val = parse_number_token(tot_tok)
        tot_b = int(round(t_val)) if t_val is not None else 0

    w_val = parse_number_token(with_fs_tok)
    with_fs = int(round(w_val)) if w_val is not None else 0
    all_dash = all(t == "-" for t in fin_tokens)

    def fval(idx: int) -> Optional[float]:
        if all_dash:
            return None
        v = parse_number_token(fin_tokens[idx])
        return 0.0 if v is None else round(v * scale_factor, 2)

    return {
        "total_barangays": tot_b,
        "barangays_with_fs": with_fs,
        "assets_php": fval(0),
        "liabilities_php": fval(1),
        "equity_php": fval(2),
        "revenue_php": fval(3),
        "expenses_php": fval(4),
        "surplus_deficit_php": fval(5),
    }


# ---------------------------------------------------------------------------
# Database Persistence & Reconciliation
# ---------------------------------------------------------------------------

def load_inventory(zip_path: Path) -> Dict[str, dict]:
    inv = {}
    with zipfile.ZipFile(zip_path) as z:
        if "COA_LGU_AFR/inventory.tsv" in z.namelist():
            txt = z.read("COA_LGU_AFR/inventory.tsv").decode("utf-8", errors="replace")
            reader = csv.DictReader(txt.splitlines(), delimiter="\t")
            for row in reader:
                inv[f"COA_LGU_AFR/{row['filename']}"] = row
    return inv


def get_or_create_lgu(
    conn: sqlite3.Connection,
    cache: Dict[Tuple[str, str, str], int],
    lgu_type: str,
    province_name: str,
    canonical_name: str,
    current_region_code: str,
    notes: Optional[str] = None,
) -> int:
    key = (lgu_type, province_name, canonical_name)
    if key in cache:
        return cache[key]
    cur = conn.execute(
        "SELECT lgu_id FROM lgus WHERE lgu_type=? AND province_name=? AND canonical_name=?",
        key,
    )
    row = cur.fetchone()
    if row:
        cache[key] = row[0]
        return row[0]
    cur = conn.execute(
        "INSERT INTO lgus (lgu_type, canonical_name, province_name, current_region_code, notes) VALUES (?, ?, ?, ?, ?)",
        (lgu_type, canonical_name, province_name, current_region_code, notes),
    )
    lgu_id = cur.lastrowid
    cache[key] = lgu_id
    return lgu_id


def parse_year_filter(expr: str) -> set:
    if not expr or expr.lower() == "all":
        return set(range(2002, 2026))
    years = set()
    for part in expr.split(","):
        part = part.strip()
        if "-" in part:
            a, b = part.split("-", 1)
            years.update(range(int(a), int(b) + 1))
        else:
            years.add(int(part))
    return years


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse COA LGU AFR Part III Financial Profiles")
    parser.add_argument("--zip", default="COA_LGU_AFR_2002-2025.zip", help="Path to COA AFR zip archive")
    parser.add_argument("--schema", default="schema.sql", help="Path to SQL schema file")
    parser.add_argument("--db", default="data/lgu_financials.sqlite", help="Output SQLite DB path")
    parser.add_argument("--out-dir", default="data", help="Output directory for CSV & audit report")
    parser.add_argument("--years", default="all", help="Year filter, e.g. '2014-2025' or 'all'")
    args = parser.parse_args()

    zip_path = Path(args.zip)
    schema_path = Path(args.schema)
    db_path = Path(args.db)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    target_years = parse_year_filter(args.years)
    inventory = load_inventory(zip_path)

    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    conn.executescript(schema_path.read_text(encoding="utf-8"))

    all_lgu_rows: List[dict] = []
    all_brgy_rows: List[dict] = []
    all_summary_rows: List[dict] = []
    all_unparsed: List[dict] = []
    report_meta: List[dict] = []

    lgu_cache: Dict[Tuple[str, str, str], int] = {}

    for fy, member, std, def_scale, lgu_cols, brgy_cols in REPORT_CONFIGS:
        if fy not in target_years:
            continue
        print(f"[{fy}] Extracting {member}...", flush=True)
        pages = extract_pdf_pages(zip_path, member)
        buckets = extract_profile_sections(pages)

        profile_pages = [p for plist in buckets.values() for p, _ in plist]
        p_start = min(profile_pages) if profile_pages else None
        p_end = max(profile_pages) if profile_pages else None
        inv_row = inventory.get(member, {})
        notes = None
        if fy in (2008, 2009, 2010, 2012):
            notes = "Municipalities (and Barangays in 2010, 2012) only; Provinces & Cities are in narrative excerpts"

        conn.execute(
            """
            INSERT INTO source_reports
            (fiscal_year, filename, sha256, total_pages, accounting_standard, reported_unit, scale_factor, profile_page_start, profile_page_end, notes)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fy,
                Path(member).name,
                inv_row.get("sha256"),
                len(pages),
                std,
                "thousand_pesos" if def_scale == 1000 else "exact_pesos",
                def_scale,
                p_start,
                p_end,
                notes,
            ),
        )

        yr_lgu_counts: Dict[str, int] = {}
        for ttype in ("province", "city", "municipality"):
            if not buckets[ttype]:
                continue
            rows, sums, unp = parse_lgu_table_pages(
                buckets[ttype], fy, ttype, std, def_scale, lgu_cols, Path(member).name
            )
            all_lgu_rows.extend(rows)
            all_summary_rows.extend(sums)
            all_unparsed.extend(unp)
            yr_lgu_counts[ttype] = len(rows)

        if buckets["barangay"] and brgy_cols > 0:
            brows, bsums, bunp = parse_barangay_table_pages(
                buckets["barangay"], fy, std, def_scale, brgy_cols, Path(member).name
            )
            all_brgy_rows.extend(brows)
            all_summary_rows.extend(bsums)
            all_unparsed.extend(bunp)
            yr_lgu_counts["barangay"] = len(brows)

        print(f"       Parsed pages={len(profile_pages)} counts={yr_lgu_counts}", flush=True)
        report_meta.append({
            "fiscal_year": fy,
            "file": Path(member).name,
            "total_pages": len(pages),
            "profile_pages": len(profile_pages),
            "counts": yr_lgu_counts,
        })

    # Insert LGUs, Aliases, and Financial Profiles
    duplicate_collisions = []
    for row in all_lgu_rows:
        lgu_notes = (
            f"component_unit_of:{row['parent_table_type']}"
            if row["lgu_type"] == "component_unit"
            else None
        )
        lgu_id = get_or_create_lgu(
            conn,
            lgu_cache,
            row["lgu_type"],
            row["province_name"],
            row["canonical_name"],
            row["canonical_region_code"],
            notes=lgu_notes,
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO lgu_aliases (raw_name, raw_province, lgu_type, lgu_id)
            VALUES (?, ?, ?, ?)
            """,
            (row["raw_lgu_name"], row["raw_province"], row["lgu_type"], lgu_id),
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
                    row["fiscal_year"], lgu_id, row["lgu_type"], row["reported_region_code"],
                    row["canonical_region_code"], row["province_name"], row["raw_lgu_name"],
                    row["accounting_standard"], row["reported_unit"], row["scale_factor"],
                    row["revenue_includes_transfers"], row["has_submitted_fs"],
                    row["assets_php"], row["liabilities_php"], row["equity_php"],
                    row["revenue_php"], row["expenses_php"],
                    row["net_financial_assistance_subsidy_php"],
                    row["net_other_non_operating_income_php"],
                    row["surplus_deficit_php"], row["cash_beginning_php"],
                    row["net_cash_flow_php"], row["cash_ending_php"],
                    row["equity_check_diff_php"], row["surplus_check_diff_php"],
                    row["cash_check_diff_php"], row["source_file"], row["source_page"],
                ),
            )
            row["lgu_id"] = lgu_id
        except sqlite3.IntegrityError as exc:
            duplicate_collisions.append({
                "fiscal_year": row["fiscal_year"],
                "lgu_id": lgu_id,
                "lgu_type": row["lgu_type"],
                "province": row["province_name"],
                "canonical_name": row["canonical_name"],
                "raw_lgu_name": row["raw_lgu_name"],
                "region": row["reported_region_code"],
                "page": row["source_page"],
                "error": str(exc),
            })

    # Insert Barangay Profiles
    brgy_collisions = []
    for row in all_brgy_rows:
        parent_id = None
        for ptype in ("city", "municipality"):
            c_parent = canonicalize_lgu_name(row["raw_lgu_name"], ptype, row["reported_region_code"])
            p_prov = resolve_city_province(c_parent, row["reported_region_code"], row["province_name"]) if ptype == "city" else row["province_name"]
            if (ptype, p_prov, c_parent) in lgu_cache:
                parent_id = lgu_cache[(ptype, p_prov, c_parent)]
                break
        row["lgu_id"] = parent_id
        try:
            conn.execute(
                """
                INSERT INTO barangay_financial_profiles (
                    fiscal_year, lgu_id, reported_region_code, canonical_region_code,
                    province_name, raw_lgu_name, accounting_standard, reported_unit, scale_factor,
                    total_barangays, barangays_with_fs, submission_rate_pct,
                    assets_php, liabilities_php, equity_php, revenue_php, expenses_php, surplus_deficit_php,
                    equity_check_diff_php, surplus_check_diff_php, source_file, source_page
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["fiscal_year"], parent_id, row["reported_region_code"],
                    row["canonical_region_code"], row["province_name"], row["raw_lgu_name"],
                    row["accounting_standard"], row["reported_unit"], row["scale_factor"],
                    row["total_barangays"], row["barangays_with_fs"], row["submission_rate_pct"],
                    row["assets_php"], row["liabilities_php"], row["equity_php"],
                    row["revenue_php"], row["expenses_php"], row["surplus_deficit_php"],
                    row["equity_check_diff_php"], row["surplus_check_diff_php"],
                    row["source_file"], row["source_page"],
                ),
            )
        except sqlite3.IntegrityError as exc:
            brgy_collisions.append({
                "fiscal_year": row["fiscal_year"],
                "region": row["reported_region_code"],
                "province": row["province_name"],
                "raw_lgu_name": row["raw_lgu_name"],
                "page": row["source_page"],
                "error": str(exc),
            })

    # Insert Summary Totals
    for srow in all_summary_rows:
        conn.execute(
            """
            INSERT INTO regional_summary_totals (
                fiscal_year, table_type, total_level, region_code, province_name,
                assets_php, liabilities_php, equity_php, revenue_php, expenses_php,
                net_financial_assistance_subsidy_php, net_other_non_operating_income_php,
                surplus_deficit_php, cash_beginning_php, net_cash_flow_php, cash_ending_php,
                total_barangays, barangays_with_fs, source_file, source_page
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                srow["fiscal_year"], srow["table_type"], srow["total_level"],
                srow.get("region_code"), srow.get("province_name", ""),
                srow.get("assets_php"), srow.get("liabilities_php"), srow.get("equity_php"),
                srow.get("revenue_php"), srow.get("expenses_php"),
                srow.get("net_financial_assistance_subsidy_php"),
                srow.get("net_other_non_operating_income_php"),
                srow.get("surplus_deficit_php"), srow.get("cash_beginning_php"),
                srow.get("net_cash_flow_php"), srow.get("cash_ending_php"),
                srow.get("total_barangays"), srow.get("barangays_with_fs"),
                srow["source_file"], srow["source_page"],
            ),
        )

    conn.commit()

    # Export CSVs
    lgu_csv_path = out_dir / "lgu_financial_profiles.csv"
    lgu_fields = [
        "fiscal_year", "lgu_id", "lgu_type", "reported_region_code", "canonical_region_code",
        "province_name", "canonical_name", "raw_lgu_name", "accounting_standard",
        "reported_unit", "scale_factor", "revenue_includes_transfers", "has_submitted_fs",
        "assets_php", "liabilities_php", "equity_php", "revenue_php", "expenses_php",
        "net_financial_assistance_subsidy_php", "net_other_non_operating_income_php",
        "surplus_deficit_php", "cash_beginning_php", "net_cash_flow_php", "cash_ending_php",
        "equity_check_diff_php", "surplus_check_diff_php", "cash_check_diff_php",
        "source_file", "source_page",
    ]
    with lgu_csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=lgu_fields, extrasaction="ignore")
        w.writeheader()
        for r in all_lgu_rows:
            if "lgu_id" in r:
                w.writerow(r)

    brgy_csv_path = out_dir / "barangay_financial_profiles.csv"
    brgy_fields = [
        "fiscal_year", "lgu_id", "reported_region_code", "canonical_region_code",
        "province_name", "raw_lgu_name", "accounting_standard", "reported_unit",
        "scale_factor", "total_barangays", "barangays_with_fs", "submission_rate_pct",
        "assets_php", "liabilities_php", "equity_php", "revenue_php", "expenses_php",
        "surplus_deficit_php", "equity_check_diff_php", "surplus_check_diff_php",
        "source_file", "source_page",
    ]
    with brgy_csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=brgy_fields, extrasaction="ignore")
        w.writeheader()
        for r in all_brgy_rows:
            w.writerow(r)

    # Reconciliation against COA published Grand Totals (matching component_unit to its parent tier)
    reconciliation = []
    cur = conn.execute(
        """
        SELECT s.fiscal_year, s.table_type, s.assets_php
        FROM regional_summary_totals s
        WHERE s.total_level = 'grand_total' AND s.table_type IN ('province', 'city', 'municipality')
        ORDER BY s.fiscal_year, s.table_type
        """
    )
    for fy, ttype, gt_assets in cur.fetchall():
        if ttype == "city":
            parsed_sum = conn.execute(
                """
                SELECT COALESCE(SUM(p.assets_php), 0)
                FROM lgu_financial_profiles p
                JOIN lgus l ON l.lgu_id = p.lgu_id
                WHERE p.fiscal_year=? AND (p.lgu_type='city' OR (p.lgu_type='component_unit' AND l.notes='component_unit_of:city'))
                """,
                (fy,),
            ).fetchone()[0]
        elif ttype == "province":
            parsed_sum = conn.execute(
                """
                SELECT COALESCE(SUM(p.assets_php), 0)
                FROM lgu_financial_profiles p
                JOIN lgus l ON l.lgu_id = p.lgu_id
                WHERE p.fiscal_year=? AND (p.lgu_type IN ('province', 'regional_gov') OR (p.lgu_type='component_unit' AND l.notes='component_unit_of:province'))
                """,
                (fy,),
            ).fetchone()[0]
        else:
            parsed_sum = conn.execute(
                "SELECT COALESCE(SUM(assets_php), 0) FROM lgu_financial_profiles WHERE fiscal_year=? AND lgu_type=?",
                (fy, ttype),
            ).fetchone()[0]
        diff = round(parsed_sum - (gt_assets or 0), 2)
        pct = round(100.0 * diff / gt_assets, 4) if gt_assets else None
        reconciliation.append({
            "fiscal_year": fy,
            "table_type": ttype,
            "coa_grand_total_assets_php": gt_assets,
            "parsed_sum_assets_php": parsed_sum,
            "diff_php": diff,
            "diff_pct": pct,
        })

    total_submitted = conn.execute("SELECT COUNT(*) FROM lgu_financial_profiles WHERE has_submitted_fs=1").fetchone()[0]
    eq_fail = conn.execute(
        "SELECT COUNT(*) FROM lgu_financial_profiles WHERE has_submitted_fs=1 AND ABS(equity_check_diff_php) > scale_factor * 2"
    ).fetchone()[0]
    sur_fail = conn.execute(
        "SELECT COUNT(*) FROM lgu_financial_profiles WHERE has_submitted_fs=1 AND ABS(surplus_check_diff_php) > scale_factor * 2"
    ).fetchone()[0]
    cash_fail = conn.execute(
        "SELECT COUNT(*) FROM lgu_financial_profiles WHERE has_submitted_fs=1 AND ABS(cash_check_diff_php) > scale_factor * 2"
    ).fetchone()[0]

    audit_report = {
        "total_lgu_rows": len(all_lgu_rows),
        "total_barangay_rows": len(all_brgy_rows),
        "total_summary_rows": len(all_summary_rows),
        "unique_lgus": conn.execute("SELECT COUNT(*) FROM lgus").fetchone()[0],
        "duplicate_collisions_count": len(duplicate_collisions),
        "duplicate_collisions_sample": duplicate_collisions[:25],
        "barangay_collisions_count": len(brgy_collisions),
        "barangay_collisions_sample": brgy_collisions[:25],
        "unparsed_lines_count": len(all_unparsed),
        "unparsed_lines_sample": all_unparsed[:30],
        "accounting_identity_checks": {
            "submitted_rows": total_submitted,
            "equity_failures_gt_2units": eq_fail,
            "surplus_failures_gt_2units": sur_fail,
            "cash_failures_gt_2units": cash_fail,
        },
        "grand_total_reconciliation": reconciliation,
        "reports": report_meta,
    }
    audit_path = out_dir / "parse_audit_report.json"
    audit_path.write_text(json.dumps(audit_report, indent=2), encoding="utf-8")

    conn.close()
    print(f"\nDone! DB={db_path}, Audit={audit_path}")
    print(f"LGUs={audit_report['unique_lgus']}, LGU rows={len(all_lgu_rows)}, Brgy rows={len(all_brgy_rows)}, Unparsed={len(all_unparsed)}, Collisions={len(duplicate_collisions)}, BrgyCollisions={len(brgy_collisions)}")


if __name__ == "__main__":
    main()

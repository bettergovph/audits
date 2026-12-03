#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = [
#   "pyarrow>=18.0.0",
# ]
# ///
"""Build the complete Hugging Face dataset bundle in ``dist/huggingface/``.

Generates:
  - ``data/*.parquet``       21 strongly-typed ZSTD Apache Parquet tables (13 NGA + 6 LGU + 2 manifests)
  - ``pdfs/{nga,lgu}/*.pdf`` 100 official COA source PDFs (53 NGA + 47 LGU), SHA-256 verified
  - ``sqlite/*.sqlite``      Normalized SQLite warehouses (`nga_financials.sqlite`, `lgu_financials.sqlite`)
  - ``manifests/*``          CSV & JSON provenance and cross-check audit manifests
  - ``manifest.json``        Artifact index with byte sizes, SHA-256 digests, and row/column counts
  - ``README.md``            Hugging Face Dataset Card with typed YAML `configs:`

Usage:
  uv run scripts/prepare_huggingface.py
  uv run scripts/prepare_huggingface.py --repo-id bettergovph/coa-audits --out-dir dist/huggingface
  uv run scripts/prepare_huggingface.py --no-pdfs --no-sqlite
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO_ID = "bettergovph/coa-audits"
DEFAULT_OUT_DIR = ROOT / "dist" / "huggingface"
BATCH_SIZE = 50_000

NGA_SQLITE = ROOT / "data" / "nga_financials.sqlite"
LGU_SQLITE = ROOT / "data" / "lgu_financials.sqlite"
NGA_ZIP = ROOT / "COA_NGA_AFR_1997-2025.zip"
LGU_ZIP = ROOT / "COA_LGU_AFR_2002-2025.zip"
SOURCES_MANIFEST_CSV = ROOT / "data" / "data_sources_manifest.csv"
CROSS_CHECK_CSV = ROOT / "data" / "cross_check_audit.csv"
METHODOLOGY_JSON = ROOT / "web" / "public" / "data" / "sources_methodology.json"


@dataclass(frozen=True)
class TableSpec:
    config_name: str
    scope: str
    db_path: Path
    sql_table: str
    years: str
    description: str
    is_default: bool = False


SQLITE_TABLES: list[TableSpec] = [
    # NGA (13 tables)
    TableSpec(
        "nga_dept_financial_summary",
        "NGA",
        NGA_SQLITE,
        "nga_dept_financial_summary",
        "1997–2025",
        "Annual departmental & constitutional office balance sheet, performance, and equity summary (PHP)",
        is_default=True,
    ),
    TableSpec(
        "nga_departments",
        "NGA",
        NGA_SQLITE,
        "nga_departments",
        "1997–2025",
        "Canonical & historical NGA department/constitutional office registry",
    ),
    TableSpec(
        "nga_dept_fs_lines",
        "NGA",
        NGA_SQLITE,
        "nga_dept_fs_lines",
        "1997–2025",
        "Line-by-line departmental financial statements (Balance Sheet, Income/Performance, Cash Flows, Changes in Equity)",
    ),
    TableSpec(
        "nga_agencies",
        "NGA",
        NGA_SQLITE,
        "nga_agencies",
        "1997–2025",
        "Canonical agency & bureau registry linked to parent NGA departments",
    ),
    TableSpec(
        "nga_agency_aliases",
        "NGA",
        NGA_SQLITE,
        "nga_agency_aliases",
        "1997–2025",
        "Historical COA spelling variants mapped to canonical NGA agencies",
    ),
    TableSpec(
        "nga_agency_saaodb",
        "NGA",
        NGA_SQLITE,
        "nga_agency_saaodb",
        "2008–2025",
        "Statement of Appropriations, Allotments, Obligations, Disbursements, and Balances (SAAODB)",
    ),
    TableSpec(
        "nga_agency_schedules",
        "NGA",
        NGA_SQLITE,
        "nga_agency_schedules",
        "2002–2025",
        "Agency-level financial position and performance schedules reconciled to departmental totals",
    ),
    TableSpec(
        "nga_audit_opinions",
        "NGA",
        NGA_SQLITE,
        "nga_audit_opinions",
        "2008–2025",
        "COA Annual Audit Report (AAR) opinions per NGA entity and fiscal year",
    ),
    TableSpec(
        "nga_audit_findings",
        "NGA",
        NGA_SQLITE,
        "nga_audit_findings",
        "2008–2025",
        "Itemized audit observations, findings, and categories across NGA entities",
    ),
    TableSpec(
        "nga_prior_year_recs",
        "NGA",
        NGA_SQLITE,
        "nga_prior_year_recs",
        "2010–2025",
        "Implementation status of prior-year COA audit recommendations (implemented, partially implemented, not implemented)",
    ),
    TableSpec(
        "nga_overdraft_allotments",
        "NGA",
        NGA_SQLITE,
        "nga_overdraft_allotments",
        "2002–2025",
        "Agencies with obligations exceeding allotments (overdrafts in allotments)",
    ),
    TableSpec(
        "nga_commitment_fees",
        "NGA",
        NGA_SQLITE,
        "nga_commitment_fees",
        "2002–2025",
        "Foreign loan commitment fees incurred by availing agencies and projects",
    ),
    TableSpec(
        "nga_source_reports",
        "NGA",
        NGA_SQLITE,
        "nga_source_reports",
        "1997–2025",
        "Provenance metadata for the 53 NGA source PDF volumes",
    ),
    # LGU (6 tables)
    TableSpec(
        "lgu_financial_profiles",
        "LGU",
        LGU_SQLITE,
        "lgu_financial_profiles",
        "2002–2025",
        "Per-LGU financial profiles (Assets, Liabilities, Equity, Revenue, Expenses, Cash Flows) in exact PHP",
    ),
    TableSpec(
        "lgus_enriched",
        "LGU",
        LGU_SQLITE,
        "lgus",
        "2002–2025",
        "Canonical LGU registry enriched with PSA PSGC Q2 2024 codes, income/city class, and 2015/2020/2024 populations",
    ),
    TableSpec(
        "lgu_historical_line_items",
        "LGU",
        LGU_SQLITE,
        "lgu_historical_line_items",
        "2002–2007",
        "Legacy Volume III-B sub-accounts (IRA, local taxes, personal services, MOOE, PPE, cash flows)",
    ),
    TableSpec(
        "barangay_financial_profiles",
        "LGU",
        LGU_SQLITE,
        "barangay_financial_profiles",
        "2010–2025",
        "Combined Barangay financial profiles and FS submission rates aggregated by parent city/municipality",
    ),
    TableSpec(
        "lgu_audit_opinions",
        "LGU",
        LGU_SQLITE,
        "lgu_audit_opinions",
        "2008–2025",
        "Normalized COA audit opinions (Unmodified, Qualified, Adverse, Disclaimer, Not Audited) for LGUs",
    ),
    TableSpec(
        "lgu_audit_findings",
        "LGU",
        LGU_SQLITE,
        "lgu_audit_findings",
        "2017–2025",
        "Itemized audit opinion bases and observations for Local Government Units",
    ),
]


def sha256_file(path: Path) -> str:
    """Compute hex SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def fmt_size(num_bytes: int) -> str:
    """Format byte size cleanly for human-readable reports."""
    if num_bytes >= 1024 * 1024 * 1024:
        return f"{num_bytes / (1024 ** 3):.2f} GB"
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 ** 2):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


def sqlite_type_to_arrow(decl_type: str) -> pa.DataType:
    """Map SQLite column type declaration strictly to PyArrow scalar type."""
    upper = (decl_type or "").upper()
    if "INT" in upper:
        return pa.int64()
    if any(tok in upper for tok in ("REAL", "FLOAT", "DOUBLE", "NUM", "DEC")):
        return pa.float64()
    return pa.string()


def coerce_cell(val: Any, target_type: pa.DataType) -> Any:
    """Safely coerce cell values to match strong Arrow column types."""
    if val is None or val == "":
        return None
    if pa.types.is_int64(target_type):
        if isinstance(val, bool):
            return int(val)
        if isinstance(val, int):
            return val
        if isinstance(val, float):
            return int(round(val))
        return int(float(str(val).strip()))
    if pa.types.is_float64(target_type):
        return float(val)
    if pa.types.is_boolean(target_type):
        if isinstance(val, bool):
            return val
        s = str(val).strip().lower()
        if s in ("true", "1", "yes"):
            return True
        if s in ("false", "0", "no"):
            return False
        return None
    return str(val)


def write_parquet_from_columns(
    out_path: Path,
    schema: pa.Schema,
    batches_iter,
) -> tuple[int, int]:
    """Stream batches into a ZSTD Parquet file using temporary file swap."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(".parquet.part")
    total_rows = 0
    try:
        with pq.ParquetWriter(tmp_path, schema, compression="zstd", use_dictionary=True) as writer:
            wrote_any = False
            for col_lists in batches_iter:
                arrays = [
                    pa.array(col_lists[i], type=field.type)
                    for i, field in enumerate(schema)
                ]
                table = pa.Table.from_arrays(arrays, schema=schema)
                writer.write_table(table)
                total_rows += table.num_rows
                wrote_any = True
            if not wrote_any:
                empty_arrays = [pa.array([], type=field.type) for field in schema]
                writer.write_table(pa.Table.from_arrays(empty_arrays, schema=schema))
        os.replace(tmp_path, out_path)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise
    return total_rows, len(schema)


def export_sqlite_table(spec: TableSpec, out_dir: Path) -> dict[str, Any]:
    """Export one SQLite table to typed ZSTD Parquet and verify row parity."""
    con = sqlite3.connect(spec.db_path)
    try:
        cols_info = con.execute(f'PRAGMA table_info("{spec.sql_table}")').fetchall()
        if not cols_info:
            raise RuntimeError(f"Table {spec.sql_table} not found in {spec.db_path}")

        fields = [pa.field(col[1], sqlite_type_to_arrow(col[2])) for col in cols_info]
        schema = pa.schema(fields)
        expected_rows = con.execute(f'SELECT COUNT(*) FROM "{spec.sql_table}"').fetchone()[0]
        col_names_sql = ", ".join(f'"{f.name}"' for f in schema)

        def batch_gen():
            cur = con.execute(f'SELECT {col_names_sql} FROM "{spec.sql_table}"')
            while True:
                rows = cur.fetchmany(BATCH_SIZE)
                if not rows:
                    break
                cols_data = [[] for _ in schema]
                for row in rows:
                    for idx, field in enumerate(schema):
                        cols_data[idx].append(coerce_cell(row[idx], field.type))
                yield cols_data

        out_path = out_dir / "data" / f"{spec.config_name}.parquet"
        written_rows, num_cols = write_parquet_from_columns(out_path, schema, batch_gen())
        if written_rows != expected_rows:
            raise RuntimeError(
                f"Row mismatch for {spec.config_name}: SQLite has {expected_rows}, wrote {written_rows}"
            )
    finally:
        con.close()

    size_bytes = out_path.stat().st_size
    return {
        "config_name": spec.config_name,
        "scope": spec.scope,
        "years": spec.years,
        "description": spec.description,
        "default": spec.is_default,
        "rel_path": f"data/{spec.config_name}.parquet",
        "rows": written_rows,
        "columns": num_cols,
        "size_bytes": size_bytes,
        "sha256": sha256_file(out_path),
    }


def export_csv_manifest_table(
    csv_path: Path,
    config_name: str,
    scope: str,
    years: str,
    description: str,
    typed_cols: dict[str, pa.DataType],
    out_dir: Path,
    extra_fn=None,
    extra_fields: list[pa.Field] | None = None,
) -> dict[str, Any]:
    """Convert a CSV manifest into a strongly-typed ZSTD Parquet file."""
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
        headers = list(rows[0].keys()) if rows else []

    fields = [pa.field(h, typed_cols.get(h, pa.string())) for h in headers]
    if extra_fields:
        fields.extend(extra_fields)
    schema = pa.schema(fields)

    def batch_gen():
        cols_data = [[] for _ in schema]
        for row in rows:
            for idx, field in enumerate(fields[: len(headers)]):
                cols_data[idx].append(coerce_cell(row.get(field.name), field.type))
            if extra_fn:
                extras = extra_fn(row)
                for j, val in enumerate(extras):
                    cols_data[len(headers) + j].append(val)
        yield cols_data

    out_path = out_dir / "data" / f"{config_name}.parquet"
    written_rows, num_cols = write_parquet_from_columns(out_path, schema, batch_gen())
    if written_rows != len(rows):
        raise RuntimeError(f"Row mismatch for {config_name}: CSV={len(rows)}, Parquet={written_rows}")

    return {
        "config_name": config_name,
        "scope": scope,
        "years": years,
        "description": description,
        "default": False,
        "rel_path": f"data/{config_name}.parquet",
        "rows": written_rows,
        "columns": num_cols,
        "size_bytes": out_path.stat().st_size,
        "sha256": sha256_file(out_path),
    }


def copy_if_changed(src: Path, dst: Path) -> None:
    """Copy a file safely if destination is absent or size/mtime differs."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    src_stat = src.stat()
    if dst.exists():
        dst_stat = dst.stat()
        if dst_stat.st_size == src_stat.st_size and int(dst_stat.st_mtime) == int(src_stat.st_mtime):
            return
    tmp = dst.with_suffix(dst.suffix + ".part")
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def extract_and_verify_pdfs(out_dir: Path) -> list[dict[str, Any]]:
    """Extract all 100 COA PDFs from ZIP archives and verify 100/100 SHA-256 hashes."""
    with SOURCES_MANIFEST_CSV.open("r", encoding="utf-8", newline="") as fh:
        manifest_rows = list(csv.DictReader(fh))

    expected_by_key: dict[tuple[str, str], str] = {}
    for row in manifest_rows:
        scope = row["scope"].strip().lower()
        fname = row["filename"].strip()
        expected_by_key[(scope, fname)] = row["sha256"].strip().lower()

    pdf_records: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    for scope, zpath in (("nga", NGA_ZIP), ("lgu", LGU_ZIP)):
        if not zpath.exists():
            raise FileNotFoundError(f"Missing source PDF archive: {zpath}")
        with zipfile.ZipFile(zpath) as zf:
            members = sorted(
                i.filename
                for i in zf.infolist()
                if i.filename.lower().endswith(".pdf") and "__MACOSX" not in i.filename
            )
            for member in members:
                fname = Path(member).name
                key = (scope, fname)
                if key not in expected_by_key:
                    raise RuntimeError(f"Unexpected PDF in {zpath.name} not in manifest: {scope}/{fname}")
                seen_keys.add(key)
                expected_sha = expected_by_key[key]
                dst = out_dir / "pdfs" / scope / fname
                dst.parent.mkdir(parents=True, exist_ok=True)

                actual_sha = sha256_file(dst) if dst.exists() else ""
                if actual_sha != expected_sha:
                    tmp = dst.with_suffix(".pdf.part")
                    digest = hashlib.sha256()
                    try:
                        with zf.open(member) as src, tmp.open("wb") as out_fh:
                            while True:
                                chunk = src.read(1024 * 1024)
                                if not chunk:
                                    break
                                out_fh.write(chunk)
                                digest.update(chunk)
                        actual_sha = digest.hexdigest()
                        if actual_sha != expected_sha:
                            tmp.unlink(missing_ok=True)
                            raise RuntimeError(
                                f"SHA-256 mismatch for {scope}/{fname}: expected {expected_sha}, got {actual_sha}"
                            )
                        os.replace(tmp, dst)
                    except Exception:
                        tmp.unlink(missing_ok=True)
                        raise

                pdf_records.append(
                    {
                        "path": f"pdfs/{scope}/{fname}",
                        "category": "pdfs",
                        "scope": scope.upper(),
                        "size_bytes": dst.stat().st_size,
                        "sha256": actual_sha,
                    }
                )

    missing = set(expected_by_key) - seen_keys
    if missing:
        raise RuntimeError(f"Manifest PDFs missing from archives: {sorted(missing)}")

    return pdf_records


def render_dataset_card(
    repo_id: str,
    configs: list[dict[str, Any]],
    pdf_count: int,
    pdf_bytes: int,
    sqlite_records: list[dict[str, Any]],
) -> str:
    """Render the Hugging Face Dataset Card (README.md) with YAML configs."""
    methodology = json.loads(METHODOLOGY_JSON.read_text(encoding="utf-8"))
    summary = methodology.get("summary", {})

    yaml_lines = [
        "---",
        "license: cc0-1.0",
        "language:",
        "- en",
        'pretty_name: Philippine Commission on Audit (COA) Annual Financial Reports — National & Local Governments (CY 1997–2025)',
        "tags:",
        "- government",
        "- philippines",
        "- public-finance",
        "- audit",
        "- coa",
        "- budget",
        "- lgu",
        "- nga",
        "- civic-tech",
        "- open-data",
        "- bettergovph",
        "size_categories:",
        "- 100K<n<1M",
        "configs:",
    ]
    for cfg in configs:
        yaml_lines.append(f"- config_name: {cfg['config_name']}")
        if cfg.get("default"):
            yaml_lines.append("  default: true")
        yaml_lines.append(f"  data_files: {cfg['rel_path']}")
    yaml_lines.append("---")

    core_rows = sum(c["rows"] for c in configs if c["scope"] in ("NGA", "LGU"))
    parquet_bytes = sum(c["size_bytes"] for c in configs)

    table_rows = []
    for c in configs:
        table_rows.append(
            f"| `{c['config_name']}` | {c['scope']} | {c['years']} | `{c['rows']:,}` | `{c['columns']}` | `{fmt_size(c['size_bytes'])}` | {c['description']} |"
        )

    sqlite_section = ""
    if sqlite_records:
        sqlite_rows = "\n".join(
            f"| `{r['path']}` | `{fmt_size(r['size_bytes'])}` | `{r['sha256'][:16]}…` |"
            for r in sqlite_records
        )
        sqlite_section = f"""
## SQLite Data Warehouses (`sqlite/`)

Ready-to-query SQLite databases (with normalized foreign keys, analytical views, and indexes):

| File | Size | SHA-256 (prefix) |
| :--- | :---: | :--- |
{sqlite_rows}
"""

    pdf_section = ""
    if pdf_count:
        pdf_section = f"""
## Official COA Source PDFs (`pdfs/`)

All **{pdf_count} official COA Annual Financial Report PDFs** (**{fmt_size(pdf_bytes)}**, SHA-256 verified against `manifests/data_sources_manifest.csv`):

- `pdfs/nga/*.pdf` — **53 PDFs** covering National Government Agencies (**CY 1997–2025**)
- `pdfs/lgu/*.pdf` — **47 PDFs** covering Local Government Units (**CY 2002–2025**)
"""

    body = f"""# Philippine Commission on Audit (COA) Annual Financial Reports — National & Local Governments (CY 1997–2025)

Normalized, strongly-typed **Apache Parquet** tables, **SQLite warehouses**, QA verification manifests, and all **{summary.get('totalPdfs', 100)} official COA Annual Financial Report PDFs** covering:

- **National Government Agencies (NGA):** **CY 1997–2025 (29 Years)** across **53 COA PDFs** (departments, constitutional offices, agencies, SUCs, SAAODB budget execution, audit opinions, itemized findings, and prior-year recommendations).
- **Local Government Units (LGU):** **CY 2002–2025 (24 Years)** across **47 COA PDFs** covering provinces, cities, municipalities, barangay aggregates, PSA PSGC Q2 2024 classifications & census populations, and audit opinions/findings.

**Total structured dataset:** **{core_rows:,} normalized core rows** across **19 tables** (+ **2 provenance/audit manifests** = **{len(configs)} Parquet configs**, **{fmt_size(parquet_bytes)}** ZSTD compressed), reconciled with **{summary.get('totalChecks', 235)} automated cross-checks** (**{summary.get('checksExact', 209)} EXACT**, **{summary.get('checksExplained', 26)} EXPLAINED**, **{summary.get('checksWarn', 0)} WARN**) and **0 CID font-encoding errors**.

- **Interactive Web Explorer:** https://audits.bettergov.ph
- **REST API, OpenAPI 3.1 & MCP Server:** https://audits.bettergov.ph/docs
- **Public Cloudflare R2 Mirror:** https://audits-assets.bettergov.ph
- **Open-Source Pipeline & Web Code:** https://github.com/bettergovph/audits

> **Independent and unofficial.** Maintained by [BetterGov.ph](https://bettergov.ph) as an independent civic open-data archive extracted from published COA Annual Financial Reports. Not affiliated with or endorsed by the Commission on Audit. All monetary columns (`*_php`) are normalized to exact **Philippine Pesos (PHP)**.

---

## Parquet Tables (`configs`)

Each table in `data/*.parquet` is registered as a named dataset config in the Dataset Viewer:

| Config | Scope | Years | Rows | Cols | Compressed | Description |
| :--- | :---: | :---: | ---: | :---: | :---: | :--- |
{chr(10).join(table_rows)}
{sqlite_section}{pdf_section}
## Usage Examples

### Load with Hugging Face `datasets`

```python
from datasets import load_dataset

# Load Departmental Financial Summaries (default config)
nga_summary = load_dataset("{repo_id}", "nga_dept_financial_summary", split="train")

# Load Local Government Financial Profiles
lgu_profiles = load_dataset("{repo_id}", "lgu_financial_profiles", split="train")
```

### Query Directly with DuckDB

```sql
SELECT fiscal_year, canonical_region_code, ROUND(SUM(assets_php) / 1e12, 2) AS assets_trillion_php
FROM 'hf://datasets/{repo_id}/data/lgu_financial_profiles.parquet'
WHERE has_submitted_fs = 1
GROUP BY 1, 2
ORDER BY 1 DESC, 3 DESC;
```
"""
    return "\n".join(yaml_lines) + "\n\n" + body.lstrip()


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare Hugging Face dataset staging directory.")
    parser.add_argument("--repo-id", default=DEFAULT_REPO_ID, help=f"Target HF repo ID (default: {DEFAULT_REPO_ID})")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help=f"Staging dir (default: {DEFAULT_OUT_DIR})")
    parser.add_argument("--no-pdfs", action="store_true", help="Skip extracting the 100 COA source PDFs")
    parser.add_argument("--no-sqlite", action="store_true", help="Skip copying the 2 SQLite databases")
    args = parser.parse_args()

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    for req in (NGA_SQLITE, LGU_SQLITE, SOURCES_MANIFEST_CSV, CROSS_CHECK_CSV, METHODOLOGY_JSON):
        if not req.exists():
            print(f"ERROR: Required input file not found: {req}", file=sys.stderr)
            sys.exit(1)

    print(f"Staging Hugging Face bundle into {out_dir} (repo_id={args.repo_id})...")
    configs: list[dict[str, Any]] = []
    files_index: list[dict[str, Any]] = []

    print("1/4 Exporting 19 SQLite tables to ZSTD Parquet...")
    for spec in SQLITE_TABLES:
        meta = export_sqlite_table(spec, out_dir)
        configs.append(meta)
        files_index.append(
            {
                "path": meta["rel_path"],
                "category": "parquet",
                "scope": meta["scope"],
                "rows": meta["rows"],
                "columns": meta["columns"],
                "size_bytes": meta["size_bytes"],
                "sha256": meta["sha256"],
            }
        )
        print(f"  -> {meta['rel_path']}: {meta['rows']:,} rows, {meta['columns']} cols ({fmt_size(meta['size_bytes'])})")

    print("2/4 Exporting 2 manifest Parquet tables & staging raw manifests...")
    src_meta = export_csv_manifest_table(
        csv_path=SOURCES_MANIFEST_CSV,
        config_name="data_sources_manifest",
        scope="Provenance",
        years="1997–2025",
        description="Complete provenance, SHA-256 digests, and R2/HF paths for all 100 COA source PDFs",
        typed_cols={
            "year": pa.int64(),
            "pages": pa.int64(),
            "size_bytes": pa.int64(),
            "spot_check_verified": pa.bool_(),
            "spot_check_page": pa.int64(),
        },
        out_dir=out_dir,
        extra_fields=[pa.field("hf_pdf_path", pa.string())],
        extra_fn=lambda row: [f"pdfs/{row['scope'].strip().lower()}/{row['filename'].strip()}"],
    )
    configs.append(src_meta)
    files_index.append(
        {
            "path": src_meta["rel_path"],
            "category": "parquet",
            "scope": src_meta["scope"],
            "rows": src_meta["rows"],
            "columns": src_meta["columns"],
            "size_bytes": src_meta["size_bytes"],
            "sha256": src_meta["sha256"],
        }
    )

    qa_meta = export_csv_manifest_table(
        csv_path=CROSS_CHECK_CSV,
        config_name="cross_check_audit",
        scope="QA",
        years="1997–2025",
        description="All 235 automated QA cross-checks comparing extracted figures against COA published totals",
        typed_cols={"year": pa.int64()},
        out_dir=out_dir,
    )
    configs.append(qa_meta)
    files_index.append(
        {
            "path": qa_meta["rel_path"],
            "category": "parquet",
            "scope": qa_meta["scope"],
            "rows": qa_meta["rows"],
            "columns": qa_meta["columns"],
            "size_bytes": qa_meta["size_bytes"],
            "sha256": qa_meta["sha256"],
        }
    )

    for src, rel_dst in (
        (SOURCES_MANIFEST_CSV, "manifests/data_sources_manifest.csv"),
        (CROSS_CHECK_CSV, "manifests/cross_check_audit.csv"),
        (METHODOLOGY_JSON, "manifests/sources_methodology.json"),
    ):
        dst = out_dir / rel_dst
        copy_if_changed(src, dst)
        files_index.append(
            {
                "path": rel_dst,
                "category": "manifests",
                "size_bytes": dst.stat().st_size,
                "sha256": sha256_file(dst),
            }
        )

    sqlite_records: list[dict[str, Any]] = []
    if not args.no_sqlite:
        print("3/4 Staging SQLite warehouses...")
        for src in (NGA_SQLITE, LGU_SQLITE):
            rel_dst = f"sqlite/{src.name}"
            dst = out_dir / rel_dst
            copy_if_changed(src, dst)
            rec = {
                "path": rel_dst,
                "category": "sqlite",
                "size_bytes": dst.stat().st_size,
                "sha256": sha256_file(dst),
            }
            sqlite_records.append(rec)
            files_index.append(rec)
            print(f"  -> {rel_dst} ({fmt_size(rec['size_bytes'])})")
    else:
        print("3/4 Skipping SQLite warehouses (--no-sqlite).")

    pdf_records: list[dict[str, Any]] = []
    if not args.no_pdfs:
        print("4/4 Extracting and verifying 100 COA source PDFs...")
        pdf_records = extract_and_verify_pdfs(out_dir)
        files_index.extend(pdf_records)
        print(f"  -> Verified {len(pdf_records)}/100 PDFs ({fmt_size(sum(r['size_bytes'] for r in pdf_records))})")
    else:
        print("4/4 Skipping COA source PDFs (--no-pdfs).")

    readme_text = render_dataset_card(
        repo_id=args.repo_id,
        configs=configs,
        pdf_count=len(pdf_records),
        pdf_bytes=sum(r["size_bytes"] for r in pdf_records),
        sqlite_records=sqlite_records,
    )
    (out_dir / "README.md").write_text(readme_text, encoding="utf-8")

    category_summary: dict[str, dict[str, int]] = {}
    for entry in files_index:
        cat = entry["category"]
        bucket = category_summary.setdefault(cat, {"files": 0, "bytes": 0})
        bucket["files"] += 1
        bucket["bytes"] += entry["size_bytes"]

    manifest_doc = {
        "repo_id": args.repo_id,
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "license": "cc0-1.0",
        "total_files": len(files_index) + 2,  # + README.md & manifest.json
        "total_data_bytes": sum(e["size_bytes"] for e in files_index),
        "categories": category_summary,
        "parquet_configs": configs,
        "files": files_index,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest_doc, indent=2), encoding="utf-8")

    print("\n=== Hugging Face Staging Complete ===")
    print(f"Parquet tables : {len(configs)} files ({fmt_size(category_summary['parquet']['bytes'])})")
    if "pdfs" in category_summary:
        print(f"Source PDFs    : {category_summary['pdfs']['files']} files ({fmt_size(category_summary['pdfs']['bytes'])})")
    if "sqlite" in category_summary:
        print(f"SQLite DBs     : {category_summary['sqlite']['files']} files ({fmt_size(category_summary['sqlite']['bytes'])})")
    print(f"Manifests      : {category_summary['manifests']['files']} files ({fmt_size(category_summary['manifests']['bytes'])})")
    print(f"Total staged   : {manifest_doc['total_files']} files ({fmt_size(manifest_doc['total_data_bytes'])})")
    print(f"Dataset Card   : {out_dir / 'README.md'}")


if __name__ == "__main__":
    main()

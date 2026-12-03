# BetterGov.ph — Philippine Public Audits (`audits.bettergov.ph`)

Open-source civic data warehouse, Python PDF-extraction & QA remediation pipeline, REST API, Model Context Protocol (MCP) server, and interactive web explorer covering **100 official Commission on Audit (COA) Annual Financial Reports** (`42,882` PDF pages / `783.22 MB`):

- **National Government Agencies (NGA):** **CY 1997–2025 (29 Years)** across `53` COA PDFs (departments, constitutional offices, agencies, SUCs, budget execution / SAAODB, audit opinions, findings, and prior-year recommendations).
- **Local Government Units (LGU):** **CY 2002–2025 (24 Years)** across `47` COA PDFs covering `1,934` unified LGUs (`4,621` canonical/historical variants), PSA PSGC Q2 2024 classifications & census populations, barangay aggregates, and audit opinions/findings.

| Resource | URL |
| :--- | :--- |
| **Web Explorer (Live)** | https://audits.bettergov.ph (National: `/nga` · Local: `/local`) |
| **Sources, PDFs & QA Ledger** | https://audits.bettergov.ph/sources · Methodology: https://audits.bettergov.ph/methodology |
| **Interactive API Docs & OpenAPI 3.1** | https://audits.bettergov.ph/docs · https://audits.bettergov.ph/api/v1/openapi.json |
| **Stateless Streamable MCP Server** | https://audits.bettergov.ph/mcp |
| **Public R2 Dataset Mirror** | https://audits-assets.bettergov.ph |
| **Hugging Face Dataset (Parquet + PDFs + SQLite)** | https://huggingface.co/datasets/bettergovph/coa-audits |
| **SQLite / Schema Docs** | [`schema_nga.sql`](schema_nga.sql) · [`schema.sql`](schema.sql) · [`ANALYSIS_AND_SCHEMA.md`](ANALYSIS_AND_SCHEMA.md) |

---

## Verification & Coverage Summary

All extracted financial figures are cross-checked against COA published regional, departmental, and grand totals:

- **100 / 100 COA Source PDFs** hashed (`SHA-256`) and spot-checked (`73/73` record-level PDF spot checks passed)
- **235 Automated Financial Cross-Checks:** **`209 EXACT`**, **`26 EXPLAINED`**, **`0 WARN`**
- **19 Normalized CSV Exports:** **`947,751` total rows**, **`0` CID font-encoding errors**

---

## Download the Datasets (No Credentials Required)

Contributors can explore datasets without parsing PDFs from scratch. All normalized SQLite databases, CSV tables, provenance manifests, and source COA PDFs are hosted publicly on Cloudflare R2 (`https://audits-assets.bettergov.ph`).

### Option 1: One-Command Python Downloader (`scripts/download_datasets.py`)

Uses Python 3 standard library only (`>= 3.10`, zero external dependencies):

```bash
# Download both SQLite warehouses, all 19 CSVs, and provenance/audit manifests into ./data/
python3 scripts/download_datasets.py --all

# Or select only what you need:
python3 scripts/download_datasets.py --sqlite      # SQLite databases only (~143.6 MB total)
python3 scripts/download_datasets.py --csv         # All 19 normalized CSV tables (13 NGA + 6 LGU)
python3 scripts/download_datasets.py --manifests   # Provenance CSV, QA cross-check ledger & methodology JSON

# Optionally download official COA source PDFs (verified by SHA-256):
python3 scripts/download_datasets.py --pdfs --scope nga --year 2025
python3 scripts/download_datasets.py --pdfs        # All 100 COA PDFs (783.22 MB)
```

### Option 2: Direct Download URLs

#### SQLite Data Warehouses

| Dataset | Coverage | Size | Direct URL |
| :--- | :--- | :---: | :--- |
| **National Government (`nga_financials.sqlite`)** | CY 1997–2025 · 13 tables | `104.36 MB` | https://audits-assets.bettergov.ph/sqlite/nga_financials.sqlite |
| **Local Government (`lgu_financials.sqlite`)** | CY 2002–2025 · 10 tables | `39.22 MB` | https://audits-assets.bettergov.ph/sqlite/lgu_financials.sqlite |

#### Provenance & QA Audit Manifests

| File | Description | Size | Direct URL |
| :--- | :--- | :---: | :--- |
| **Source PDF Manifest** | All 100 COA PDFs with `SHA-256`, page counts & direct PDF URLs | `0.04 MB` | https://audits-assets.bettergov.ph/manifests/data_sources_manifest.csv |
| **Automated QA Cross-Check Ledger** | All 235 cross-checks (`EXACT` / `EXPLAINED` / `WARN`) | `0.07 MB` | https://audits-assets.bettergov.ph/manifests/cross_check_audit.csv |
| **Full Methodology & Catalog JSON** | Machine-readable document, CSV & QA verification index | `0.18 MB` | https://audits-assets.bettergov.ph/manifests/sources_methodology.json |

#### National Government (NGA) CSV Exports (13 Tables — CY 1997–2025)

| File | Rows | Size | Direct URL |
| :--- | ---: | :---: | :--- |
| `nga_departments.csv` | `1,049` | `0.07 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_departments.csv |
| `nga_dept_financial_summary.csv` | `967` | `0.17 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_dept_financial_summary.csv |
| `nga_dept_fs_lines.csv` | `774,162` | `80.77 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_dept_fs_lines.csv |
| `nga_agencies.csv` | `4,649` | `0.39 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_agencies.csv |
| `nga_agency_aliases.csv` | `4,583` | `0.28 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_agency_aliases.csv |
| `nga_agency_saaodb.csv` | `3,630` | `0.96 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_agency_saaodb.csv |
| `nga_agency_schedules.csv` | `11,672` | `2.44 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_agency_schedules.csv |
| `nga_audit_opinions.csv` | `2,601` | `1.71 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_audit_opinions.csv |
| `nga_audit_findings.csv` | `3,286` | `2.04 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_audit_findings.csv |
| `nga_prior_year_recs.csv` | `1,137` | `0.24 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_prior_year_recs.csv |
| `nga_overdraft_allotments.csv` | `849` | `0.07 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_overdraft_allotments.csv |
| `nga_commitment_fees.csv` | `545` | `0.10 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_commitment_fees.csv |
| `nga_source_reports.csv` | `53` | `0.01 MB` | https://audits-assets.bettergov.ph/csv/nga/nga_source_reports.csv |

#### Local Government (LGU) CSV Exports (6 Tables — CY 2002–2025)

| File | Rows | Size | Direct URL |
| :--- | ---: | :---: | :--- |
| `lgus_enriched.csv` | `4,621` | `0.37 MB` | https://audits-assets.bettergov.ph/csv/lgu/lgus_enriched.csv |
| `lgu_financial_profiles.csv` | `41,298` | `9.64 MB` | https://audits-assets.bettergov.ph/csv/lgu/lgu_financial_profiles.csv |
| `lgu_historical_line_items.csv` | `10,695` | `2.71 MB` | https://audits-assets.bettergov.ph/csv/lgu/lgu_historical_line_items.csv |
| `barangay_financial_profiles.csv` | `25,706` | `4.16 MB` | https://audits-assets.bettergov.ph/csv/lgu/barangay_financial_profiles.csv |
| `lgu_audit_opinions.csv` | `15,761` | `1.84 MB` | https://audits-assets.bettergov.ph/csv/lgu/lgu_audit_opinions.csv |
| `lgu_audit_findings.csv` | `40,487` | `16.86 MB` | https://audits-assets.bettergov.ph/csv/lgu/lgu_audit_findings.csv |

#### Official COA Source PDFs (100 PDFs — `783.22 MB`)

Every individual COA Annual Financial Report PDF (`53` NGA + `47` LGU) is directly downloadable by filename:

- **NGA PDFs (CY 1997–2025):** `https://audits-assets.bettergov.ph/pdfs/nga/<filename>` (e.g., `2025_NGA_Volume_I.pdf`)
- **LGU PDFs (CY 2002–2025):** `https://audits-assets.bettergov.ph/pdfs/lgu/<filename>` (e.g., `2025_Volume_I.pdf`)

See [`data_sources_manifest.csv`](https://audits-assets.bettergov.ph/manifests/data_sources_manifest.csv) or https://audits.bettergov.ph/sources for the complete clickable index and `SHA-256` checksums.

---

## Quickstart: Run the Web Explorer Locally

Pre-built static JSON bundles for both National and Local dashboards live in [`web/public/data/`](web/public/data/), so **frontend and Worker contributors can run the full site immediately without downloading SQLite databases or PDFs**:

```bash
cd web
pnpm install --frozen-lockfile
pnpm dev              # Vite dev server on http://localhost:5162
```

Production build & local Cloudflare Worker preview (serves SPA + `/api/v1/*` + `/mcp` + `/docs`):

```bash
cd web
cp .env.example .env  # Uses https://audits-assets.bettergov.ph
pnpm run build
pnpm run dev:worker   # Runs Wrangler Worker locally on port 5162
pnpm run deploy       # Deploys Worker + static assets (maintainers)
```

---

## Public REST API & MCP Server

A unified Cloudflare Worker ([`web/worker/`](web/worker/)) serves a read-only, CORS-open REST API (`/api/v1/*`), interactive documentation (`/docs`), an OpenAPI 3.1 spec (`/api/v1/openapi.json`), and a stateless Streamable HTTP MCP server (`POST /mcp`).

### Key REST Endpoints

| Endpoint | Description |
| :--- | :--- |
| `GET /api/v1` | API discovery index and dataset links |
| `GET /api/v1/openapi.json` | Machine-readable OpenAPI 3.1.0 specification |
| `GET /api/v1/overview` | Macro 24-year LGU totals by tier, 18-region summaries, audit trajectory & benchmarks |
| `GET /api/v1/lgus` | Search & filter `1,934` unified LGUs (`?q=`, `type=`, `region=`, `province=`, `income_class=`, `opinion=`, `sort=`, `limit=`, `offset=`) |
| `GET /api/v1/lgus/:slug` | Full 24-year LGU dossier, reconstructed statements, 2002–2007 sub-accounts & findings by slug or 10-digit PSGC |
| `GET /api/v1/compare` | Side-by-side comparison of 2–5 LGUs (`?slugs=city-makati,city-cebu-cebu&year=2025&metric=assets`) |
| `GET /api/v1/regions` & `/regions/:code` | All 18 Philippine regions (`NCR`, `CAR`, `R01`–`R13`, `NIR`, `BARMM`) and LGU rosters |
| `GET /api/v1/years` & `/years/:year` | Nationwide LGU & Barangay aggregates snapshot for CY 2002–2025 |
| `GET /api/v1/opinions` | COA audit opinion trajectory & filterable LGU opinion table |
| `GET /api/v1/sources` | Accounting standards (`NGAS`, `PPSAS`, `IPSAS`), PSA PSGC coverage & R2 asset index |

### Stateless Streamable HTTP MCP Server (`POST /mcp`)

```bash
claude mcp add --transport http ph-public-audits https://audits.bettergov.ph/mcp
```

Or configure any MCP client (Cursor, Windsurf, Claude Desktop):

```json
{
  "mcpServers": {
    "ph-public-audits": {
      "type": "http",
      "url": "https://audits.bettergov.ph/mcp"
    }
  }
}
```

---

## Reproducing the Python Extraction, QA & Build Pipeline

Requires **Python 3.12+** and **`poppler-utils`** (`pdftotext`, `pdfinfo`).

### 1. Local Government (LGU) Pipeline (`CY 2002–2025`)

With `COA_LGU_AFR_2002-2025.zip` in the project root (or PDFs downloaded via `scripts/download_datasets.py --pdfs --scope lgu`):

```bash
python3 scripts/parse_part3.py
python3 scripts/parse_2002_2007.py
python3 scripts/parse_excerpts_2008_2012.py
python3 scripts/parse_audit_opinions.py
python3 scripts/clean_lgu_names.py
python3 scripts/enrich_psgc.py          # Optional: set PSA_SNAPSHOT_DIR=/path/to/psa/snapshots
python3 scripts/remediate_lgu_qa.py
python3 scripts/export_and_verify.py
python3 scripts/build_web_data.py
```

### 2. National Government (NGA) Pipeline (`CY 1997–2025`)

With `COA_NGA_AFR_1997-2025.zip` in the project root:

```bash
python3 -m scripts.nga.process_all_years
python3 -m scripts.nga.merge_and_build_web   # Runs remediate_nga_qa.py + rebuilds NGA CSVs & web JSONs
```

If you already downloaded `data/nga_financials.sqlite` via `scripts/download_datasets.py --sqlite` and only want to re-run QA remediation & rebuild NGA CSVs/JSONs:

```bash
python3 -m scripts.nga.merge_and_build_web --skip-merge
```

### 3. Cross-Check Audit Ledger & Provenance Manifests

Regenerates `data/data_sources_manifest.csv`, `data/cross_check_audit.csv`, and `web/public/data/sources_methodology.json` (verifying `0 WARN` across all 235 checks):

```bash
python3 scripts/build_sources_audit.py
```

### 4. Hugging Face Dataset Preparation & Upload

Uses [`uv`](https://docs.astral.sh/uv/) inline script dependencies (PEP 723, no manual virtualenv setup required):

```bash
# Stage 21 strongly-typed ZSTD Parquet tables, 100 SHA-256-verified COA PDFs,
# 2 SQLite warehouses, manifests, and Hugging Face Dataset Card in dist/huggingface/
uv run scripts/prepare_huggingface.py

# Dry-run preflight (verifies HF_TOKEN / org permissions and prints staged totals)
HF_TOKEN=... uv run scripts/upload_to_huggingface.py --dry-run

# Live upload (all artifacts, or --parquet-only / --skip-pdfs / --skip-sqlite)
HF_TOKEN=... uv run scripts/upload_to_huggingface.py --repo-id bettergovph/coa-audits
```

---

## Repository Layout

```
.
├── schema.sql                 # LGU SQLite / D1 schema (CY 2002–2025)
├── schema_nga.sql             # NGA SQLite / D1 schema (CY 1997–2025)
├── ANALYSIS_AND_SCHEMA.md     # Historical COA eras, normalization rules & schema docs
├── scripts/
│   ├── download_datasets.py     # Contributor dataset downloader from audits-assets.bettergov.ph
│   ├── prepare_huggingface.py   # Stages Parquet + PDFs + SQLite + Dataset Card in dist/huggingface/
│   ├── upload_to_huggingface.py # Uploads staged dataset bundle (with --dry-run preflight) to HF Hub
│   ├── build_sources_audit.py   # 235-check QA cross-check ledger & PDF spot-check generator
│   ├── remediate_lgu_qa.py    # Idempotent LGU data QA remediation
│   ├── remediate_nga_qa.py    # Idempotent NGA data QA remediation
│   ├── parse_*.py             # LGU PDF parsers (2002–2025), PSGC enrichment & web JSON builders
│   └── nga/                   # NGA PDF parsers (1997–2025), merger & web JSON builders
└── web/
    ├── src/                   # React 19 + TypeScript + Vite 7 + Recharts frontend
    ├── worker/                # Cloudflare Worker REST API, OpenAPI 3.1, /docs & /mcp server
    └── public/data/           # Pre-built NGA, LGU & sources JSON bundles
```

---

## Contributing, Data Attribution & License

Contributions are warmly welcomed — please read [`CONTRIBUTING.md`](CONTRIBUTING.md) before opening a pull request.

- **Code & Schemas:** Released under the [`MIT License`](LICENSE).
- **Financial Reports:** Derived from public-domain Annual Financial Reports published by the **Commission on Audit (COA)** of the Republic of the Philippines, enriched with Philippine Standard Geographic Code (PSGC) classifications and census populations from the **Philippine Statistics Authority (PSA)**.

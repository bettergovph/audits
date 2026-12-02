# BetterGov.ph — COA LGU Financial Statements Explorer (CY 2002–2025)

Open-source civic data pipeline, normalized SQLite/Cloudflare D1 schema, and interactive web explorer covering **24 years (CY 2002–2025)** of Philippine Local Government Unit (LGU) financial statements published by the Commission on Audit (COA).

- **Web Explorer & API Worker:** [`web/`](web/) (React 19 + TypeScript + Vite 7 + Recharts + Cloudflare Worker REST API & MCP Server, styled in the BetterGov.ph editorial design system)
- **API & MCP Reference Docs:** `/docs` · **OpenAPI 3.1 Spec:** `/api/v1/openapi.json` · **MCP Endpoint:** `POST /mcp`
- **Database Schema (SQLite / Cloudflare D1):** [`schema.sql`](schema.sql)
- **Full Technical & Reconciliation Analysis:** [`ANALYSIS_AND_SCHEMA.md`](ANALYSIS_AND_SCHEMA.md)
- **Open Data Archive (Cloudflare R2 Bucket):** `r2://lgu-audit` (`csv/`, `sqlite/`, `manifests/`)

---

## What Is Inside

| Dataset | Coverage | Records | Source Reports |
| :--- | :---: | :---: | :--- |
| **Unified LGU Registry** | 18 Regions · 24 Years | `1,927` unified entities (`4,439` raw variants) | Enriched with PSA PSGC Q2 2024 (`82/82` prov, `149/149` cities, `1,491/1,493` mun) & 2015/2020/2024 census populations |
| **LGU Financial Profiles** | CY 2002–2025 | `41,298` rows | Normalized Balance Sheet, Financial Performance & Cash Flows in exact Philippine Pesos (`*_php`) |
| **Historical Line Items** | CY 2002–2007 | `10,695` rows | Granular sub-accounts (`Cash`, `Receivables`, `PPE`, `IRA`, `Property Tax`, `Personal Services`, `MOOE`, `Operating/Investing/Financing Cash Flows`) |
| **Barangay Aggregates** | CY 2010–2025 | `25,709` rows | Combined barangay financials & FS submission rates per parent city/municipality |
| **Audit Opinions** | CY 2008–2010, 2012, 2018–2025 | `14,035` rows | Normalized (`Unmodified`, `Qualified`, `Adverse`, `Disclaimer`, `Not Audited`) from Volume III Excerpts & Volume II Part I |

---

## Web Explorer Highlights (`web/`)

- **Understand Your Locality (`/lgu/:slug`)**: Search any Province, City, Municipality, or PSGC code to view:
  - **Citizen Health Cards**: Assets/Resident & Revenue/Resident benchmarked against peer medians of the same tier and income class, Debt-to-Assets %, 24-Year CAGR, and Audit Track Record.
  - **Cross-Year Interactive Charts (2002–2025)**: Assets/Liabilities/Equity, Revenue/Expenses/Surplus, Cash Flow, and Barangay Aggregates — with `Total (₱M)` vs `Per Resident (₱)` toggle and inline **Compare Peer LGU** overlay.
  - **Reconstructed Accounting Statements**: Formal *Statement of Financial Position*, *Statement of Financial Performance*, and *Statement of Cash Flows* with Prior-Year YoY %, Compact (`₱M/B`) vs Exact Pesos (`₱0.00`) toggle, expanded 2002–2007 sub-accounts, inline accounting-equation checks, PDF page citations, and 1-click CSV download.
- **Directory (`/lgus`), 18 Regions (`/regions`), Year Snapshots (`/year/2025`), Audit Opinions (`/opinions`), and Methodology (`/methodology`)**.

---

## Quickstart: Run the Frontend Locally

Pre-built JSON bundles (`overview.json`, `directory.json`, 18 `regions/*.json`, and 24 `years/*.json`) live in `web/public/data/`, so you can run the web app right away without the raw PDFs:

```bash
cd web
pnpm install --frozen-lockfile
pnpm dev
```

Production build, local Cloudflare Worker preview (SPA + REST API + MCP on port `5162`), and deployment:

```bash
cd web
VITE_R2_BASE_URL="https://lgu-audit-assets.bettergov.ph" pnpm run build
pnpm run dev:worker   # Runs Wrangler Worker locally (SPA + /api/v1/* + /mcp + /docs)
pnpm run deploy       # Deploys Worker + static assets via wrangler deploy
```

---

## Public REST API (`/api/v1`), OpenAPI & MCP Server (`/mcp`)

A unified Cloudflare Worker ([`web/worker/`](web/worker/)) serves a read-only, CORS-enabled **REST API (`/api/v1/*`)**, an **OpenAPI 3.1 specification (`/api/v1/openapi.json`)**, an interactive **documentation page (`/docs`)**, and a **stateless Streamable HTTP MCP server (`POST /mcp`)** directly from the built static assets.

### REST Endpoints

| Endpoint | Description |
| :--- | :--- |
| `GET /api/v1` | API index and available endpoint templates |
| `GET /api/v1/openapi.json` | Machine-readable OpenAPI 3.1.0 specification |
| `GET /api/v1/overview` | National 24-year totals by tier, regional breakdown, audit summary, and peer benchmarks |
| `GET /api/v1/lgus` | Search & filter 1,927 unified LGUs (`?q=`, `type=`, `region=`, `province=`, `income_class=`, `opinion=`, `sort=`, `limit=`, `offset=`) |
| `GET /api/v1/lgus/:slug` | Full 24-year dossier, reconstructed FS, per-capita ratios, and 2002–2007 sub-accounts by slug or 10-digit PSGC code (`?year=`) |
| `GET /api/v1/compare` | Side-by-side comparison of 2–5 LGUs (`?slugs=city-makati,city-cebu-cebu&year=2024&metric=assets`) |
| `GET /api/v1/regions` | Summary statistics and 24-year time series across all 18 Philippine regions |
| `GET /api/v1/regions/:code` | Single-region 24-year tier breakdown and constituent LGU roster (`NCR`, `CAR`, `R01`–`R13`, `NIR`, `BARMM`) |
| `GET /api/v1/years` | Index of all 24 covered fiscal years (`2002`–`2025`) |
| `GET /api/v1/years/:year` | Nationwide LGU & optional barangay aggregates snapshot for one fiscal year (`?type=`, `region=`, `q=`, `include_barangays=true`) |
| `GET /api/v1/opinions` | COA audit opinion trajectory (`2008`–`2010`, `2012`, `2018`–`2025`) & filterable LGU opinion table |
| `GET /api/v1/sources` | Accounting era methodology (`NGAS`, `PPSAS`, `IPSAS`), PSA PSGC coverage, and Cloudflare R2 archive links |

### Stateless Streamable HTTP MCP Server (`POST /mcp`)

Exposes **9 tools** (`search_lgus`, `get_lgu`, `compare_lgus`, `get_overview`, `get_regions`, `get_region`, `get_year_summary`, `get_audit_opinions`, `get_sources_and_r2`) over JSON-RPC 2.0:

```bash
claude mcp add --transport http ph-lgu-financials https://lgu-audit.bettergov.ph/mcp
```

Or configure any MCP-compatible client (Cursor, Windsurf, Claude Desktop):

```json
{
  "mcpServers": {
    "ph-lgu-financials": {
      "type": "http",
      "url": "https://lgu-audit.bettergov.ph/mcp"
    }
  }
}
```

---

## Reproducing the Python Extraction & Normalization Pipeline

Requires Python 3.12+ and `poppler-utils` (`pdftotext`, `pdfinfo`) with `COA_LGU_AFR_2002-2025.zip` in the project root:

```bash
# 1. Initialize schema & parse 2008-2025 Part III/IV LGU + Barangay tables
python3 scripts/parse_part3.py

# 2. Parse 2002-2007 Aggregate Balance Sheet, I&E, and Cash Flow schedules
python3 scripts/parse_2002_2007.py

# 3. Parse 2008-2010 & 2012 Province/City Section 6 Excerpts + Audit Opinions
python3 scripts/parse_excerpts_2008_2012.py

# 4. Parse 2018-2025 Volume II Part I Consolidated Summary of Audit Opinions
python3 scripts/parse_audit_opinions.py

# 5. Clean multi-line PDF header-bleed / unsubmitted row noise & enrich with PSA PSGC Q2 2024
python3 scripts/clean_lgu_names.py
python3 scripts/enrich_psgc.py

# 6. Export CSVs, verify 24-year totals, and rebuild web JSON bundles
python3 scripts/export_and_verify.py
python3 scripts/build_web_data.py
```

---

## Cloudflare R2 Open-Data Bucket

Normalized CSV exports (`csv/*.csv`), the SQLite database (`sqlite/lgu_financials.sqlite`), and reconciliation manifests (`manifests/*.json`) are uploaded via [`scripts/upload_to_r2.sh`](scripts/upload_to_r2.sh):

```bash
set -a; source ~/.bettergov/.env; set +a
R2_BUCKET="lgu-audit" ./scripts/upload_to_r2.sh
# Optionally include the 317 MB source PDF archive:
# R2_BUCKET="lgu-audit" ./scripts/upload_to_r2.sh --include-archive
```

---

## Contributing & License

Contributions are welcome! Please read [`CONTRIBUTING.md`](CONTRIBUTING.md) before opening a pull request. Released under the [`MIT License`](LICENSE).

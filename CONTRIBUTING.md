# Contributing to BetterGov.ph — Philippine Public Audits

Thank you for helping make **29 years of National Government (`CY 1997–2025`)** and **24 years of Local Government (`CY 2002–2025`)** public-finance data from the Commission on Audit (COA) open, verifiable, and easy for Filipino citizens, journalists, and researchers to explore!

---

## 1. Frontend, API & MCP Contributors (No Dataset Download Needed)

Pre-built JSON bundles (`web/public/data/`) are tracked in Git so you can work on the React UI, REST API (`/api/v1`), OpenAPI spec, or MCP server immediately:

```bash
git clone https://github.com/bettergovph/audits.git
cd audits/web
cp .env.example .env
pnpm install --frozen-lockfile
pnpm dev
```

Before opening a PR affecting `web/`, verify the production TypeScript & Vite build passes with zero errors:

```bash
cd web
pnpm run build
```

---

## 2. Data, Parser & QA Contributors

All compiled SQLite warehouses, 19 normalized CSVs, provenance manifests, and 100 official COA source PDFs are hosted publicly on Cloudflare R2 (`https://audits-assets.bettergov.ph`). You do **not** need Cloudflare credentials to download or verify the datasets.

### Download Datasets Locally

```bash
# Download SQLite DBs, all 19 CSVs, and provenance/audit manifests into ./data/
python3 scripts/download_datasets.py --all

# Download specific subsets or official COA PDFs (SHA-256 verified):
python3 scripts/download_datasets.py --sqlite
python3 scripts/download_datasets.py --csv --manifests
python3 scripts/download_datasets.py --pdfs --scope nga --year 2025
```

See the full list of direct download URLs in [`README.md`](README.md#download-the-datasets-no-credentials-required).

### Rebuilding & Running QA Checks

If you modify LGU or NGA parsers, remediation rules, or web JSON builders, re-run the relevant pipeline and verification scripts before submitting your PR:

```bash
# NGA QA remediation + CSV exports + web JSON rebuild (when data/nga_financials.sqlite exists)
python3 -m scripts.nga.merge_and_build_web --skip-merge

# LGU QA remediation + CSV exports + web JSON rebuild (when data/lgu_financials.sqlite exists)
python3 scripts/remediate_lgu_qa.py
python3 scripts/export_and_verify.py
python3 scripts/build_web_data.py

# Full 235-check cross-audit ledger & provenance JSON (requires 0 WARN and 0 CID errors)
python3 scripts/build_sources_audit.py
```

---

## 3. Preserve COA Source Fidelity

1. **Never fabricate or smooth published COA numbers.** Discrepancies printed in an official COA Annual Financial Report PDF must be documented transparently rather than overwritten with synthetic figures (note exceptions only where COA errata or multi-page row wrapping is verified).
2. **Preserve `NULL` vs. `0`.** When an LGU or agency did not submit financial statements (`has_submitted_fs = 0` or `-` in COA tables), store `NULL` rather than `0`.
3. **Preserve historical labels alongside canonical groupings.** Keep both `reported_region_code` (what COA printed in that year, e.g., `R04`, `ARMM`, `SUB-REGION XVI`) and `canonical_region_code` (current 18-region structure), plus raw agency/department aliases.
4. **Document PDF errata & edge cases.** Add clear notes in [`ANALYSIS_AND_SCHEMA.md`](ANALYSIS_AND_SCHEMA.md), the QA remediation scripts, and [`web/src/components/MethodologyTab.tsx`](web/src/components/MethodologyTab.tsx).

---

## 4. Reporting Data Discrepancies

If a figure on `audits.bettergov.ph` differs from an official COA Annual Financial Report, please open an issue on https://github.com/bettergovph/audits/issues with:

- The exact page URL or slug (e.g., `/nga/departments/dpwh` or `/lgu/city-makati`) and fiscal year (e.g., `CY 2021`).
- The exact COA source PDF filename (`YYYY_NGA_Volume_*.pdf` or `YYYY_Volume_*.pdf`) and PDF page number.
- What the official COA PDF prints versus what appears in the table, CSV, or API response.

---

## 5. Security & PR Hygiene

- **Never commit** `.env` files, API tokens, credentials, large `.sqlite` / `.csv` / `.zip` / `.pdf` binaries (all are excluded via [`.gitignore`](.gitignore)), or hardcoded machine-specific filesystem paths.
- Keep frontend rendering free of unsafe DOM injection (`dangerouslySetInnerHTML`, `innerHTML`) and validate all route/query parameters in `web/worker/`.
- Keep pull requests focused, explain the verification checks you ran, and include screenshots for UI changes.

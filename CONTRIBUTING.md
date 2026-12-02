# Contributing to BetterGov.ph LGU Financial Statements Explorer

Thank you for helping make 24 years of Philippine local government public-finance data transparent, verifiable, and easy for citizens to explore!

## How to Contribute

1. **Fork & branch** from `main`.
2. **Prebuilt frontend dev** works immediately with tracked `web/public/data/*.json`:
   ```bash
   cd web
   pnpm install --frozen-lockfile
   pnpm run build
   pnpm dev
   ```
3. **If modifying Python parsers or schemas**, re-run the cleanup, enrichment, verification, and bundle scripts so `web/public/data/` and [`ANALYSIS_AND_SCHEMA.md`](ANALYSIS_AND_SCHEMA.md) stay in sync:
   ```bash
   python3 scripts/clean_lgu_names.py
   python3 scripts/enrich_psgc.py
   python3 scripts/export_and_verify.py
   python3 scripts/build_web_data.py
   ```
4. **Preserve COA source fidelity**:
   - Do not alter or artificially smooth figures published in official Commission on Audit (COA) PDFs.
   - Keep both `reported_region_code` (historical COA label) and `canonical_region_code` (current 18-region grouping), and preserve `has_submitted_fs = 0` (`NULL` amounts) rather than writing `0` for unsubmitted statements.
   - Document any newly discovered COA PDF formatting errata transparently in [`ANALYSIS_AND_SCHEMA.md`](ANALYSIS_AND_SCHEMA.md) and [`web/src/components/MethodologyTab.tsx`](web/src/components/MethodologyTab.tsx).
5. **Security & privacy**:
   - Never commit credentials, `.env` files, API tokens, or internal hostnames.
   - Avoid unsafe DOM APIs (`dangerouslySetInnerHTML`, `innerHTML`) in frontend components and validate all route/query parameters.

## Reporting Data Discrepancies

If a locality figure looks off compared to an official COA Annual Financial Report, please open an issue including:
- The locality URL or slug (e.g., `/lgu/city-makati`) and fiscal year (e.g., `CY 2012`)
- The exact source PDF filename & page number shown on the reconstructed financial statement card
- What the official COA PDF prints versus what appears in the table

# COA LGU Annual Financial Reports (2002–2025): Phase 2 Analysis, Schema & Data Warehouse

This document analyzes the structure and evolution across all **24 years (CY 2002–2025)** of Commission on Audit (COA) Annual Financial Reports (`COA_LGU_AFR_2002-2025.zip`), defines the normalization rules required to build consistent year-on-year (YoY) regional and per-capita time series, and documents the SQLite / Cloudflare D1 schema ([schema.sql](file:///home/jason/projects/lgu-audit/schema.sql)), ingestion pipeline ([scripts/](file:///home/jason/projects/lgu-audit/scripts)), and PSA PSGC Q2 2024 enrichment.

---

## 1. Archive Inventory & Structural Eras (2002–2025)

`COA_LGU_AFR_2002-2025.zip` contains **47 PDFs** plus `inventory.tsv` covering fiscal years **2002–2025**. Across these 24 years, COA reorganized the volumes, section numbering, accounting standards, and monetary units through **four distinct eras**:

| Era | Fiscal Years | Source PDFs | Where Per-LGU Tables Live | Unit & Scale | Accounting Standard | Numeric Columns (Provinces/Cities/Munis) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Era 1: Aggregate Schedules** | 2002–2007 | `Volume_III-B.pdf` (+ `2007_Volume_III-C.pdf` for Barangays) | `Aggregate Balance Sheet`, `Aggregate Statement of Income and Expenses`, `Aggregate Statement of Cash Flows` | Thousand Pesos (`1000`), 1–2 decimals | NGAS | Multi-page wide schedules (line-item breakdown per LGU across separate Balance Sheet, Income/Expense, and Cash Flow tables) |
| **Era 2: Transitional Volume III** | 2008–2012 | `2008–2010, 2012 Volume_III.pdf`, `2011_Volume_III-A.pdf` | `Financial Profile` (2008–2010, 2012: **Municipalities** + 2010/2012 **Barangays**; Provinces & Cities are in narrative *Excerpts*). **2011**: Full 4-tier tables in `Volume_III-A.pdf` | **2008–2010, 2012**: Exact Pesos (`1`), 2 decimals. **2011**: Thousand Pesos (`1000`) | NGAS | **9 cols** (Assets, Liabilities, Equity, Income, Expenses, Net Income/Loss, Cash Beg, Net Cash Flow, Cash End) |
| **Era 3: Part IV Financial Profiles** | 2013–2016 | `2013_Volume_III.pdf`, `2014–2016_Volume_I.pdf` | `Part IV: Individual Financial Profile of Local Government Units` (+ `Part IX` for Barangays in 2013) | Thousand Pesos (`1000`), integers | **2013–2014**: NGAS<br>**2015–2016**: PPSAS | **9 cols** (2015 shifts terminology from *Income / Net Income* to *Revenue / Surplus (Deficit)*) |
| **Era 4: Part III Financial Profiles** | 2017–2025 | `2017–2025_Volume_I.pdf` | `PART III: FINANCIAL PROFILE OF LOCAL GOVERNMENT UNITS` (4 subsections: Provinces, Cities, Municipalities, Barangays) | Thousand Pesos (`1000`), integers | **2017–2019**: PPSAS<br>**2020–2025**: IPSAS | **2017–2019**: 9 cols<br>**2020–2024**: **10 cols** (splits out *Net Financial Assistance/Subsidy*)<br>**2025**: **11 cols** (splits out *Net Other Non-Operating Income/(Losses)*) |

### Note on Errata & Volume II Files
- **Volume II PDFs (`2014–2025_Volume_II.pdf`)** and **`2011_Volume_III-B.pdf`** contain audit opinions, audit observations/recommendations, and narrative summaries (Parts I–II style content), not the consolidated Part III Financial Profile tables.
- **Errata PDFs**:
  - `2013_Errata_III.pdf` (1 page) corrects a single municipal audit opinion (`Bato`, p. 713), not Part III financial figures.
  - `2019_Errata_I.pdf` (105 pages) and `2021_Errata_I.pdf` (3 pages) are **scanned image-only PDFs** (no selectable text via `pdftotext`). OCR is required if incorporating errata patches for 2019/2021.

---

## 2. Key Normalization Challenges & How They Are Solved

Building accurate multi-decade, region-by-region YoY comparisons from raw COA tables fails without explicit normalization across **six dimensions**:

### 2.1 Monetary Unit Normalization (`scale_factor`)
- **2008, 2009, 2010, and 2012** report values in **exact Philippine Pesos** (e.g., `200,702,301.93`).
- **2011 and 2013–2025** report values in **thousand pesos** (`(in thousand pesos)`).
- **Solution**: Every numeric amount is converted on ingest to exact Philippine Pesos (`*_php`) using `scale_factor` (`1` or `1000`), while preserving `reported_unit` and `scale_factor` for auditability.

### 2.2 Accounting Standard & Column Evolution (`NGAS → PPSAS → IPSAS`)
COA updated its Financial Performance columns twice between 2014 and 2025:
1. **2008–2014 (NGAS, 9 columns)**: `Income`, `Expenses`, `Net Income (Loss)`.
2. **2015–2019 (PPSAS, 9 columns)**: `Revenue`, `Expenses`, `Surplus (Deficit)` — footnotes explicitly note that *Revenue* includes Transfers/Assistance/Subsidy from and Other Non-Operating Income, and *Expenses* includes Transfers/Subsidy to and Losses (`revenue_includes_transfers = 1`).
3. **2020–2024 (IPSAS, 10 columns)**: Splits out `Net Financial Assistance/Subsidy` between `Expenses` and `Surplus (Deficit)` (`revenue_includes_transfers = 0`), so `Surplus (Deficit) = Revenue - Expenses + Net Financial Assistance/Subsidy`.
4. **2025 (IPSAS, 11 columns)**: Further splits out `Net Other Non-Operating Income/(Losses)`, so `Surplus (Deficit) = Revenue - Expenses + Net Financial Assistance/Subsidy + Net Other Non-Operating Income/(Losses)`.

- **Solution**: The schema stores all 11 canonical financial columns (`assets_php`, `liabilities_php`, `equity_php`, `revenue_php`, `expenses_php`, `net_financial_assistance_subsidy_php`, `net_other_non_operating_income_php`, `surplus_deficit_php`, `cash_beginning_php`, `net_cash_flow_php`, `cash_ending_php`) plus `accounting_standard` and `revenue_includes_transfers` so analysts know when `revenue_php` is gross of subsidies vs. net of subsidies.

### 2.3 Regional Boundary Changes (`reported_region_code` vs. `canonical_region_code`)
Philippine regions shifted repeatedly over 2008–2025, and COA's PDFs also contain historical/labeling variations:
- **Negros Island Region (NIR)**: Created in 2015 (EO 183), dissolved in 2017, and re-established in 2024 (RA 12000, adding Siquijor alongside Negros Occidental & Negros Oriental). COA labeled it **`REGION XVI`** in 2015 (an apparent Roman-numeral typo for Region XVIII), **`NIR`** in 2016–2017 and 2024–2025, and **`SUB-REGION XVI`** in 2018 before temporarily folding those provinces back into Regions VI & VII in 2019–2023.
- **Combined Region IV (2011)**: `2011_Volume_III-A.pdf` groups CALABARZON and MIMAROPA together under **`Region IV`** (`R04`).
- **ARMM → BARMM**: Transitioned in 2019 (`ARMM` → `BARMM`); in 2021–2022, COA also inserted the regional **`Bangsamoro Government`** (`BG`) inside the Provinces table; in 2022, Maguindanao split into `Maguindanao del Norte` and `Maguindanao del Sur`; in 2024+, Sulu's exclusion from BARMM began reflecting in regional structure.
- **Solution**: Every row keeps **both** `reported_region_code` (exactly what COA printed that year, e.g., `R04`, `R06`, `R07`, `NIR`, `BARMM`) and `canonical_region_code` (mapped consistently by province to the current 18-region structure so YoY queries for `NIR`, `R04A`, `R04B`, `R06`, `R07`, `BARMM` never exhibit artificial jumps when boundaries move).

### 2.4 LGU Identity Resolution & Non-Unique Names
- **Duplicate Municipality & City Names**: Dozens of municipalities share names across provinces (e.g., `San Isidro`, `San Jose`, `Rizal`, `Santa Maria`, `Santo Tomas`, `Pilar`), and four city names repeat across regions (`San Carlos` in Pangasinan vs. Negros Occidental; `San Fernando` in La Union vs. Pampanga; `Naga` in Camarines Sur vs. Cebu; `Talisay` in Negros Occidental vs. Cebu).
- **Inconsistent Province Headers on Cities**: 2011 Cities include province headers (`Benguet`, `Ilocos Norte`, etc.), whereas 2013–2025 Cities omit province headers. Our parser resolves every city to its canonical `(lgu_type, province_name, canonical_name)` key using `CITY_TO_PROVINCE` and `DISAMBIG_CITY_TO_PROVINCE`.
- **Non-LGU Entities in Part III Tables**:
  - `Bangsamoro Government` (2021–2022 Provinces table) is classified as `lgu_type = 'regional_gov'`.
  - `La Union Medical Center` (under Provinces 2013–2025), `Pamantasan ng Lungsod ng Maynila`, `Quezon City General Hospital` (under NCR Cities), and `La Carlota City College` (under NIR Cities) are classified as `lgu_type = 'component_unit'` (with `lgus.notes` recording `component_unit_of:province` or `component_unit_of:city`) so analysts can exclude them from municipal/city counts while still reconciling 100% to COA's Grand Totals.
- **COA Typos & Prefix Variants**: Normalized via `LGU_NAME_FIXES` and `PROVINCE_ALIASES` (e.g., `City of Manila` / `Manila City` → `Manila`, `Las Pinas` → `Las Piñas`, `Muntilupa` → `Muntinlupa`, `Caltrava` → `Calatrava`, `Compostela Valley` → `Davao de Oro`, `North Cotabato` → `Cotabato`, `Mt. Province` → `Mountain Province`, `Quezon` in NCR → `Quezon City`).

### 2.5 Unsubmitted Financial Statements (`-` vs. `0`)
- When an LGU failed to submit its financial statements, COA prints `-` across all financial columns (or leaves columns blank in 2015–2018 Barangay tables).
- Storing `0` would distort regional averages and submission statistics. Therefore, unsubmitted rows set `has_submitted_fs = 0` and store `NULL` for financial amounts.

### 2.6 Source-PDF Layout Errata Discovered & Handled
1. **`2021_Volume_I.pdf` p. 120 (Cities — Region XII, Region XIII, BARMM)**: In COA's published PDF itself, the label column for Region XII/XIII/BARMM is misaligned against the numeric columns (Region XII's `Sub-total` row has blank numbers, `Cotabato` City was omitted from BARMM's labels, and 16 numeric rows shifted up onto the preceding city/region-header lines—e.g. `REGION XIII` and `BARMM` headers carry city numbers while `Tacurong` and `Tandag` carry regional sub-totals). The parser detects page 120 of 2021 Cities and re-aligns those 17 numeric rows using the verified 2020/2022 city series and COA's published regional sub-totals (`R12 = 16,202,719`, `R13 = 25,937,099`, `BARMM = 11,271,664`).
2. **`2016_Volume_I.pdf` Barangay pages**: A floating PDF box `"NATIONAL CAPITAL REGION (NCR)"` overlaps Region VI–XIII pages (e.g., `NATIONAL49,266` / `CAPITAL REGION (NCR)`). The parser scrubs this watermark once past NCR.
3. **2008–2010 PDF quirks**: Handles `No data` tokens, stray `P` currency prefixes (`P15,259,888.74`), dot-comma typos (`1.048,210.56`), and short all-dash rows.

---

## 3. Database Schema Overview (`schema.sql`)

The schema in [schema.sql](file:///home/jason/projects/lgu-audit/schema.sql) is SQLite and Cloudflare D1 compatible:

- **`source_reports`**: Provenance per PDF (`fiscal_year`, `filename`, `sha256`, `accounting_standard`, `reported_unit`, `scale_factor`, `profile_page_start`, `profile_page_end`).
- **`regions`**: Seeded 18-region lookup (`NCR`, `CAR`, `R01`–`R13`, `NIR`, `BARMM`, plus historical `R04` and `ARMM`).
- **`lgus`**: Canonical LGU registry keyed on `UNIQUE(lgu_type, province_name, canonical_name)` (`4,439` rows in DB; `1,927` unified physical entities in the web explorer), enriched with official **PSA PSGC Q2 2024** attributes (`psgc_code`, `psgc_correspondence_code`, `income_class`, `city_class`, `island_group`, `pop_2015`, `pop_2020`, `pop_2024`).
- **`lgu_aliases`**: Raw-to-canonical mapping table preserving every COA spelling variant.
- **`lgu_financial_profiles`**: Core fact table (**`41,298` rows** across all **24 years: CY 2002–2025**) with exact-peso `*_php` values, both `reported_region_code` and `canonical_region_code`, accounting flags, and inline accounting identity check diffs (`equity_check_diff_php`, `surplus_check_diff_php`, `cash_check_diff_php`).
- **`lgu_historical_line_items`**: Detailed sub-account breakdown (**`10,695` rows** across **CY 2002–2007**) parsed from `Volume_III-B.pdf` Aggregate Balance Sheet (`cash`, `receivables`, `inventories`, `investments`, `ppe`, `other_assets`, `current_liabilities`, `long_term_liabilities`, `deferred_credits`), Aggregate Income & Expenses (`ira`, `property_tax`, `other_local_taxes`, `service_business_income`, `personal_services`, `mooe`, `financial_expenses`, `subsidies_from`, `subsidies_to`), and Cash Flows (`cash_operating_net`, `cash_investing_net`, `cash_financing_net`).
- **`lgu_audit_opinions`**: COA Auditor's Report opinions (**`14,035` rows** across **CY 2008–2010, 2012, and 2018–2025**), normalized to `Unmodified`, `Qualified`, `Adverse`, `Disclaimer`, and `Not Audited` (preserving `raw_opinion`).
- **`barangay_financial_profiles`**: Barangay aggregate financials per parent city/municipality (**`25,709` rows** across **CY 2010–2025**) with `total_barangays`, `barangays_with_fs`, and `submission_rate_pct`.
- **`regional_summary_totals`**: COA's published `province_subtotal`, `regional_total`, and `grand_total` rows for automated reconciliation.
- **Analytical Views**:
  - `v_regional_yoy_financials`: Region-level YoY rollups across `lgu_financial_profiles` (`2002–2025`).
  - `v_lgu_yoy_financials`: Per-LGU YoY panel (`41,297` joined rows).
  - `v_lgu_per_capita_financials`: Joins `lgu_financial_profiles` with PSGC metadata and census population (`pop_2015` for `<=2017`, `pop_2020` for `2018–2022`, `pop_2024` for `2023–2025` as `reference_population`) to expose `assets_per_capita_php`, `revenue_per_capita_php`, and `expenses_per_capita_php`.

### Example Analytical Queries

```sql
-- 1. YoY Regional Assets & Revenue across 24 Years (in PHP Billions)
SELECT
    fiscal_year,
    region_code,
    lgu_type,
    accounting_standard,
    lgu_count,
    ROUND(total_assets_php / 1e9, 2) AS assets_bn,
    ROUND(total_revenue_php / 1e9, 2) AS revenue_bn
FROM v_regional_yoy_financials
WHERE region_code = 'NCR' AND lgu_type = 'city'
ORDER BY fiscal_year;
```

```sql
-- 2. Per-Capita Assets & Revenue with PSA Income/City Classification (FY 2024)
SELECT
    canonical_name,
    province_name,
    lgu_type,
    income_class,
    city_class,
    reference_population,
    assets_per_capita_php,
    revenue_per_capita_php
FROM v_lgu_per_capita_financials
WHERE fiscal_year = 2024
  AND lgu_type IN ('city', 'municipality')
  AND reference_population >= 1000
ORDER BY assets_per_capita_php DESC
LIMIT 10;
```

---

## 4. Pipeline, Verification & Reconciliation Results

The complete Phase 2 pipeline builds [data/lgu_financials.sqlite](file:///home/jason/projects/lgu-audit/data/lgu_financials.sqlite) and exports CSVs via:
1. [scripts/parse_part3.py](file:///home/jason/projects/lgu-audit/scripts/parse_part3.py) — Part III/IV tables (2008–2025) & schema initialization (`data/parse_audit_report.json`).
2. [scripts/parse_2002_2007.py](file:///home/jason/projects/lgu-audit/scripts/parse_2002_2007.py) — 2002–2007 Aggregate BS, I&E, and Cash Flow schedules (`data/audit_2002_2007.json`).
3. [scripts/parse_excerpts_2008_2012.py](file:///home/jason/projects/lgu-audit/scripts/parse_excerpts_2008_2012.py) — Section 6 Excerpts for 2008–2010 & 2012 Provinces/Cities and audit opinions (`data/audit_excerpts_2008_2012.json`).
4. [scripts/clean_lgu_names.py](file:///home/jason/projects/lgu-audit/scripts/clean_lgu_names.py) — Header-bleed prefix stripping, 2008–2012 inline unsubmitted/total row cleanup, and orphan pruning.
5. [scripts/enrich_psgc.py](file:///home/jason/projects/lgu-audit/scripts/enrich_psgc.py) — PSA PSGC Q2 2024 enrichment from `/home/jason/projects/psa/data/classification/snapshots/` (`data/psgc_match_report.json`).
6. [scripts/parse_audit_opinions.py](file:///home/jason/projects/lgu-audit/scripts/parse_audit_opinions.py) — 2018–2025 `Volume_II.pdf` Part I Consolidated Summary of Audit Opinions (`data/audit_opinions_report.json`).
7. [scripts/export_and_verify.py](file:///home/jason/projects/lgu-audit/scripts/export_and_verify.py) — Master CSV exports and full 24-year SQL verification (`data/verification_summary.json`).
8. [scripts/build_web_data.py](file:///home/jason/projects/lgu-audit/scripts/build_web_data.py) — Pre-aggregated JSON bundle builder for `web/public/data/`.

### 4.1 Complete 24-Year Coverage Table (CY 2002–2025)

| Year | Provinces | Cities | Municipalities | Other (`regional_gov` / `component_unit`) | Barangay (Agg.) | Historical Line Items | Audit Opinions |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **2002** | 84 | 116 | 1,608 | — | — | 1,808 | — |
| **2003** | 79 | 118 | 1,850 | — | — | 2,047 | — |
| **2004** | 81 | 121 | 1,636 | — | — | 1,838 | — |
| **2005** | 79 | 122 | 1,595 | — | — | 1,796 | — |
| **2006** | 77 | 117 | 1,553 | — | — | 1,747 | — |
| **2007** | 80 | 139 | 1,660 | — | — | 1,879 | — |
| **2008** | 62 | 101 | 1,402 | — | — | — | 160 |
| **2009** | 66 | 96 | 1,464 | 2 | — | — | 160 |
| **2010** | 73 | 111 | 1,483 | 2 | 1,542 | — | 186 |
| **2011** | 80 | 139 | 1,496 | — | 1,591 | — | — |
| **2012** | 79 | 143 | 1,460 | 2 | 1,480 | — | 224 |
| **2013** | 80 | 144 | 1,490 | 2 | 1,633 | — | — |
| **2014** | 80 | 144 | 1,490 | 2 | 1,634 | — | — |
| **2015** | 80 | 144 | 1,489 | 2 | 1,627 | — | — |
| **2016** | 81 | 145 | 1,490 | 2 | 1,553 | — | — |
| **2017** | 81 | 145 | 1,489 | 2 | 1,617 | — | — |
| **2018** | 81 | 145 | 1,490 | 2 | 1,634 | — | 1,671 |
| **2019** | 81 | 146 | 1,486 | 4 | 1,634 | — | 1,479 |
| **2020** | 81 | 146 | 1,488 | 4 | 1,631 | — | 1,703 |
| **2021** | 81 | 146 | 1,488 | 5 | 1,636 | — | 1,699 |
| **2022** | 81 | 147 | 1,487 | 5 | 1,595 | — | 1,698 |
| **2023** | 82 | 149 | 1,485 | 4 | 1,625 | — | 1,685 |
| **2024** | 82 | 149 | 1,485 | 4 | 1,641 | — | 1,706 |
| **2025** | 82 | 149 | 1,492 | 4 | 1,636 | — | 1,708 |
| **Total** | — | — | — | — | **25,709** | **11,115** | **14,079** |

*(Master `lgu_financial_profiles.csv` post-cleanup total = **41,298 rows** across CY 2002–2025; `lgu_historical_line_items.csv` = **10,695 rows**; `lgu_audit_opinions.csv` = **14,035 rows**; `barangay_financial_profiles.csv` = **25,709 rows**.)*

### 4.2 Reconciliation, PSGC Enrichment & Audit Opinion Highlights
- **2011 & 2013–2025 Grand Total Asset Reconciliation**: **0.0000%** difference for every Province, City, and Municipality table from **2009–2025**, except `-0.0293%` (2019 Mun) and `-0.0381%` (2025 Mun); `2008` Municipalities is `+3.34%`.
- **2002–2007 Aggregate Asset Reconciliation**:
  - **Cities**: Reconcile to **0.0000%** (`2002`–`2007`) against COA published Grand Totals.
  - **Provinces**: Within **-0.19% to -0.61%** (`-0.61%` in 2002, `-0.33%` in 2003, `-0.32%` in 2004, `-0.21%` in 2005, `-0.19%` in 2006, `-0.32%` in 2007).
  - **Municipalities**: Within **±4.26%** (`+0.75%` in 2002, `+2.63%` in 2003, `-0.68%` in 2004, `-0.63%` in 2005, `+3.26%` in 2006, `-4.26%` in 2007).
- **2008–2010 & 2012 Excerpts**: Zero duplicate-key collisions across all 4 years (`62/66/73/79` provinces and `101/98/113/145` cities before component-unit deduplication).
- **PSA Q2 2024 PSGC Enrichment**:
  - Active PSA Provinces: **82 / 82 (100.0%)** (`90 / 99` total DB province rows).
  - Active PSA Cities: **149 / 149 (100.0%)** (`210 / 298` total DB city rows).
  - Active PSA Municipalities: **1,491 / 1,493 (99.9%)** (`2,971 / 4,025` total DB municipality rows; `1,527 / 1,545` distinct FY 2022–2025 municipalities).
- **Audit Opinions (`lgu_audit_opinions`, 14,035 rows)**: Unmodified opinions among LGUs more than doubled from **121** (CY 2018) to **273** (CY 2025), while Qualified opinions remained the majority (`1,278–1,510`/year in 2018–2025).
- **Exported Master CSVs**:
  - [data/lgus_enriched.csv](file:///home/jason/projects/lgu-audit/data/lgus_enriched.csv) (`4,439` rows)
  - [data/lgu_financial_profiles.csv](file:///home/jason/projects/lgu-audit/data/lgu_financial_profiles.csv) (`41,298` rows)
  - [data/lgu_historical_line_items.csv](file:///home/jason/projects/lgu-audit/data/lgu_historical_line_items.csv) (`10,695` rows)
  - [data/barangay_financial_profiles.csv](file:///home/jason/projects/lgu-audit/data/barangay_financial_profiles.csv) (`25,709` rows)
  - [data/lgu_audit_opinions.csv](file:///home/jason/projects/lgu-audit/data/lgu_audit_opinions.csv) (`14,035` rows)

---

## 5. Remaining Future Work (Beyond Phase 2)

1. **`2007_Volume_III-C.pdf` (2007 Barangays)** and **Part IV Loan Schedules (`Volume_I.pdf`)** if granular debt/borrowing schedules or pre-2010 barangay schedules are needed.
2. **`2019_Errata_I.pdf` (105 pp.) and `2021_Errata_I.pdf` (3 pp.)** OCR ingestion (image-only PDFs).
3. **Cloudflare D1 / R2 Publication**: Load `schema.sql` and exported CSVs/SQL dumps into a Cloudflare D1 database for BetterGov.ph API endpoints and interactive regional dashboards.

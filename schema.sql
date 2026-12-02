-- Normalized BetterGov LGU Financial Profile Schema (SQLite / Cloudflare D1 compatible)
-- Covers COA Annual Financial Reports (AFR) for Local Governments (CY 2002-2025)
-- Primary monetary unit: exact Philippine Pesos (PHP) in *_php columns.

PRAGMA foreign_keys = ON;

-- 1. Source PDF reports metadata
CREATE TABLE IF NOT EXISTS source_reports (
    report_id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    filename TEXT NOT NULL UNIQUE,
    sha256 TEXT,
    total_pages INTEGER,
    accounting_standard TEXT NOT NULL CHECK (accounting_standard IN ('NGAS', 'PPSAS', 'IPSAS')),
    reported_unit TEXT NOT NULL CHECK (reported_unit IN ('exact_pesos', 'thousand_pesos')),
    scale_factor INTEGER NOT NULL CHECK (scale_factor IN (1, 1000)),
    profile_page_start INTEGER,
    profile_page_end INTEGER,
    notes TEXT
);

-- 2. Philippine Regions (canonical 18-region classification + historical notes)
CREATE TABLE IF NOT EXISTS regions (
    region_code TEXT PRIMARY KEY,
    canonical_name TEXT NOT NULL,
    short_name TEXT NOT NULL,
    psgc_prefix TEXT,
    active_from_year INTEGER,
    active_to_year INTEGER,
    notes TEXT
);

INSERT OR IGNORE INTO regions (region_code, canonical_name, short_name, psgc_prefix, active_from_year, active_to_year, notes) VALUES
    ('NCR',   'National Capital Region',                        'NCR',         '13', 1975, NULL, '16 cities and 1 municipality (Pateros)'),
    ('CAR',   'Cordillera Administrative Region',               'CAR',         '14', 1987, NULL, '6 provinces'),
    ('R01',   'Ilocos Region (Region I)',                       'Region I',    '01', 1972, NULL, '4 provinces'),
    ('R02',   'Cagayan Valley (Region II)',                     'Region II',   '02', 1972, NULL, '5 provinces'),
    ('R03',   'Central Luzon (Region III)',                     'Region III',  '03', 1972, NULL, '7 provinces'),
    ('R04',   'Southern Tagalog (Combined Region IV)',          'Region IV',   '04', 1972, 2002, 'Historical combined Region IV-A and IV-B as reported in 2011 AFR'),
    ('R04A',  'CALABARZON (Region IV-A)',                       'Region IV-A', '04', 2002, NULL, '5 provinces'),
    ('R04B',  'MIMAROPA Region (Region IV-B)',                  'Region IV-B', '17', 2002, NULL, '5 provinces'),
    ('R05',   'Bicol Region (Region V)',                        'Region V',    '05', 1972, NULL, '6 provinces'),
    ('R06',   'Western Visayas (Region VI)',                    'Region VI',   '06', 1972, NULL, 'Negros Occidental moved to NIR in 2015-2017 and 2024-2025'),
    ('R07',   'Central Visayas (Region VII)',                   'Region VII',  '07', 1972, NULL, 'Negros Oriental & Siquijor moved to NIR in 2015-2017 (Negros Oriental) and 2024-2025'),
    ('R08',   'Eastern Visayas (Region VIII)',                  'Region VIII', '08', 1972, NULL, '6 provinces'),
    ('R09',   'Zamboanga Peninsula (Region IX)',                'Region IX',   '09', 1972, NULL, 'Basilan & Isabela City historical nuances'),
    ('R10',   'Northern Mindanao (Region X)',                   'Region X',    '10', 1972, NULL, '5 provinces'),
    ('R11',   'Davao Region (Region XI)',                       'Region XI',   '11', 1972, NULL, 'Compostela Valley renamed Davao de Oro in 2019; Davao Occidental created 2013'),
    ('R12',   'SOCCSKSARGEN (Region XII)',                      'Region XII',  '12', 1972, NULL, '4 provinces; Cotabato City moved to BARMM'),
    ('R13',   'Caraga (Region XIII)',                           'Region XIII', '16', 1995, NULL, '5 provinces'),
    ('NIR',   'Negros Island Region',                           'NIR',         '18', 2015, NULL, 'Active 2015-2017 (EO 183) and re-established 2024+ (RA 12000; Negros Occ, Negros Or, Siquijor)'),
    ('BARMM', 'Bangsamoro Autonomous Region in Muslim Mindanao','BARMM',       '19', 1990, NULL, 'Formerly ARMM (1990-2018); Maguindanao split into del Norte & del Sur (2022); Sulu excluded per SC 2024');

-- 3. Canonical LGU Registry
-- province_name uses '' for provinces, NCR cities, and regional_gov so UNIQUE works deterministically in SQLite.
CREATE TABLE IF NOT EXISTS lgus (
    lgu_id INTEGER PRIMARY KEY AUTOINCREMENT,
    lgu_type TEXT NOT NULL CHECK (lgu_type IN ('province', 'city', 'municipality', 'regional_gov', 'component_unit')),
    canonical_name TEXT NOT NULL,
    province_name TEXT NOT NULL DEFAULT '',
    current_region_code TEXT REFERENCES regions(region_code),
    psgc_code TEXT,
    psgc_correspondence_code TEXT,
    income_class TEXT,
    city_class TEXT,
    island_group TEXT,
    pop_2015 INTEGER,
    pop_2020 INTEGER,
    pop_2024 INTEGER,
    notes TEXT,
    UNIQUE (lgu_type, province_name, canonical_name)
);

-- 4. LGU Name Aliases (maps historical / typo / prefix variants to canonical lgu_id)
CREATE TABLE IF NOT EXISTS lgu_aliases (
    alias_id INTEGER PRIMARY KEY AUTOINCREMENT,
    raw_name TEXT NOT NULL,
    raw_province TEXT NOT NULL DEFAULT '',
    lgu_type TEXT NOT NULL CHECK (lgu_type IN ('province', 'city', 'municipality', 'regional_gov', 'component_unit')),
    lgu_id INTEGER NOT NULL REFERENCES lgus(lgu_id),
    UNIQUE (lgu_type, raw_province, raw_name)
);

-- 5. Normalized LGU Financial Profiles (Provinces, Cities, Municipalities, Regional Gov)
-- All financial values normalized to exact Philippine Pesos (PHP).
CREATE TABLE IF NOT EXISTS lgu_financial_profiles (
    profile_id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    lgu_id INTEGER NOT NULL REFERENCES lgus(lgu_id),
    lgu_type TEXT NOT NULL CHECK (lgu_type IN ('province', 'city', 'municipality', 'regional_gov', 'component_unit')),
    reported_region_code TEXT NOT NULL REFERENCES regions(region_code),
    canonical_region_code TEXT NOT NULL REFERENCES regions(region_code),
    province_name TEXT NOT NULL DEFAULT '',
    raw_lgu_name TEXT NOT NULL,
    accounting_standard TEXT NOT NULL CHECK (accounting_standard IN ('NGAS', 'PPSAS', 'IPSAS')),
    reported_unit TEXT NOT NULL CHECK (reported_unit IN ('exact_pesos', 'thousand_pesos')),
    scale_factor INTEGER NOT NULL CHECK (scale_factor IN (1, 1000)),
    revenue_includes_transfers INTEGER NOT NULL CHECK (revenue_includes_transfers IN (0, 1)),
    has_submitted_fs INTEGER NOT NULL CHECK (has_submitted_fs IN (0, 1)),
    assets_php REAL,
    liabilities_php REAL,
    equity_php REAL,
    revenue_php REAL,
    expenses_php REAL,
    net_financial_assistance_subsidy_php REAL,
    net_other_non_operating_income_php REAL,
    surplus_deficit_php REAL,
    cash_beginning_php REAL,
    net_cash_flow_php REAL,
    cash_ending_php REAL,
    equity_check_diff_php REAL,
    surplus_check_diff_php REAL,
    cash_check_diff_php REAL,
    source_file TEXT NOT NULL,
    source_page INTEGER NOT NULL,
    UNIQUE (fiscal_year, lgu_id)
);

-- 6. Normalized Barangay Financial Profiles (aggregated per parent City/Municipality)
CREATE TABLE IF NOT EXISTS barangay_financial_profiles (
    barangay_profile_id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    lgu_id INTEGER REFERENCES lgus(lgu_id),
    reported_region_code TEXT NOT NULL REFERENCES regions(region_code),
    canonical_region_code TEXT NOT NULL REFERENCES regions(region_code),
    province_name TEXT NOT NULL DEFAULT '',
    raw_lgu_name TEXT NOT NULL,
    accounting_standard TEXT NOT NULL CHECK (accounting_standard IN ('NGAS', 'PPSAS', 'IPSAS')),
    reported_unit TEXT NOT NULL CHECK (reported_unit IN ('exact_pesos', 'thousand_pesos')),
    scale_factor INTEGER NOT NULL CHECK (scale_factor IN (1, 1000)),
    total_barangays INTEGER,
    barangays_with_fs INTEGER,
    submission_rate_pct REAL,
    assets_php REAL,
    liabilities_php REAL,
    equity_php REAL,
    revenue_php REAL,
    expenses_php REAL,
    surplus_deficit_php REAL,
    equity_check_diff_php REAL,
    surplus_check_diff_php REAL,
    source_file TEXT NOT NULL,
    source_page INTEGER NOT NULL,
    UNIQUE (fiscal_year, reported_region_code, province_name, raw_lgu_name)
);

-- 7. Published COA Sub-total / Regional Total / Grand Total rows for reconciliation
CREATE TABLE IF NOT EXISTS regional_summary_totals (
    summary_id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    table_type TEXT NOT NULL CHECK (table_type IN ('province', 'city', 'municipality', 'barangay')),
    total_level TEXT NOT NULL CHECK (total_level IN ('province_subtotal', 'regional_total', 'grand_total')),
    region_code TEXT REFERENCES regions(region_code),
    province_name TEXT NOT NULL DEFAULT '',
    assets_php REAL,
    liabilities_php REAL,
    equity_php REAL,
    revenue_php REAL,
    expenses_php REAL,
    net_financial_assistance_subsidy_php REAL,
    net_other_non_operating_income_php REAL,
    surplus_deficit_php REAL,
    cash_beginning_php REAL,
    net_cash_flow_php REAL,
    cash_ending_php REAL,
    total_barangays INTEGER,
    barangays_with_fs INTEGER,
    source_file TEXT NOT NULL,
    source_page INTEGER NOT NULL
);

-- 8. Historical 2002-2007 Line-Item Breakdown (from Aggregate BS, I&E, and Cash Flows)
CREATE TABLE IF NOT EXISTS lgu_historical_line_items (
    line_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    lgu_id INTEGER NOT NULL REFERENCES lgus(lgu_id),
    cash_php REAL,
    receivables_php REAL,
    inventories_php REAL,
    total_current_assets_php REAL,
    investments_php REAL,
    ppe_php REAL,
    other_assets_php REAL,
    current_liabilities_php REAL,
    long_term_liabilities_php REAL,
    total_liabilities_excl_deferred_php REAL,
    deferred_credits_php REAL,
    ira_php REAL,
    property_tax_php REAL,
    other_local_taxes_php REAL,
    service_business_income_php REAL,
    personal_services_php REAL,
    mooe_php REAL,
    financial_expenses_php REAL,
    subsidies_from_php REAL,
    subsidies_to_php REAL,
    cash_operating_net_php REAL,
    cash_investing_net_php REAL,
    cash_financing_net_php REAL,
    source_file TEXT NOT NULL,
    source_page INTEGER NOT NULL,
    UNIQUE (fiscal_year, lgu_id)
);

-- 9. COA Audit Opinions (2008-2010, 2012 Excerpts + 2018-2025 Volume II Part I)
CREATE TABLE IF NOT EXISTS lgu_audit_opinions (
    opinion_id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    lgu_id INTEGER NOT NULL REFERENCES lgus(lgu_id),
    lgu_type TEXT NOT NULL CHECK (lgu_type IN ('province', 'city', 'municipality', 'regional_gov', 'component_unit')),
    reported_region_code TEXT NOT NULL REFERENCES regions(region_code),
    canonical_region_code TEXT NOT NULL REFERENCES regions(region_code),
    province_name TEXT NOT NULL DEFAULT '',
    raw_lgu_name TEXT NOT NULL,
    audit_opinion TEXT NOT NULL CHECK (audit_opinion IN ('Unmodified', 'Qualified', 'Adverse', 'Disclaimer', 'Not Audited')),
    raw_opinion TEXT NOT NULL,
    source_file TEXT NOT NULL,
    source_page INTEGER NOT NULL,
    UNIQUE (fiscal_year, lgu_id)
);

-- 10. COA Audit Findings / Issues per LGU (from Volume II Part I "Reasons for Opinion other than Unmodified", CY 2017-2025)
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

-- Indexes for analytical queries
CREATE INDEX IF NOT EXISTS idx_lgu_profiles_year_region_type
    ON lgu_financial_profiles (fiscal_year, canonical_region_code, lgu_type);

CREATE INDEX IF NOT EXISTS idx_lgu_profiles_lgu_year
    ON lgu_financial_profiles (lgu_id, fiscal_year);

CREATE INDEX IF NOT EXISTS idx_lgu_profiles_reported_region
    ON lgu_financial_profiles (fiscal_year, reported_region_code, lgu_type);

CREATE INDEX IF NOT EXISTS idx_brgy_profiles_year_region
    ON barangay_financial_profiles (fiscal_year, canonical_region_code);

CREATE INDEX IF NOT EXISTS idx_summary_totals_year_type
    ON regional_summary_totals (fiscal_year, table_type, total_level);

CREATE INDEX IF NOT EXISTS idx_hist_line_items_lgu_year
    ON lgu_historical_line_items (lgu_id, fiscal_year);

CREATE INDEX IF NOT EXISTS idx_audit_opinions_year_region
    ON lgu_audit_opinions (fiscal_year, canonical_region_code, lgu_type, audit_opinion);

CREATE INDEX IF NOT EXISTS idx_audit_findings_lgu_year
    ON lgu_audit_findings (lgu_id, fiscal_year);

CREATE INDEX IF NOT EXISTS idx_audit_findings_year_cat
    ON lgu_audit_findings (fiscal_year, category);

CREATE INDEX IF NOT EXISTS idx_lgus_psgc
    ON lgus (psgc_code);

-- Analytical Views
CREATE VIEW IF NOT EXISTS v_regional_yoy_financials AS
SELECT
    p.fiscal_year,
    p.canonical_region_code AS region_code,
    r.canonical_name AS region_name,
    p.lgu_type,
    p.accounting_standard,
    COUNT(*) AS lgu_count,
    SUM(p.has_submitted_fs) AS submitted_count,
    ROUND(SUM(COALESCE(p.assets_php, 0)), 2) AS total_assets_php,
    ROUND(SUM(COALESCE(p.liabilities_php, 0)), 2) AS total_liabilities_php,
    ROUND(SUM(COALESCE(p.equity_php, 0)), 2) AS total_equity_php,
    ROUND(SUM(COALESCE(p.revenue_php, 0)), 2) AS total_revenue_php,
    ROUND(SUM(COALESCE(p.expenses_php, 0)), 2) AS total_expenses_php,
    ROUND(SUM(COALESCE(p.net_financial_assistance_subsidy_php, 0)), 2) AS total_net_subsidy_php,
    ROUND(SUM(COALESCE(p.net_other_non_operating_income_php, 0)), 2) AS total_net_other_non_op_php,
    ROUND(SUM(COALESCE(p.surplus_deficit_php, 0)), 2) AS total_surplus_deficit_php,
    ROUND(SUM(COALESCE(p.cash_beginning_php, 0)), 2) AS total_cash_beginning_php,
    ROUND(SUM(COALESCE(p.net_cash_flow_php, 0)), 2) AS total_net_cash_flow_php,
    ROUND(SUM(COALESCE(p.cash_ending_php, 0)), 2) AS total_cash_ending_php
FROM lgu_financial_profiles p
JOIN regions r ON r.region_code = p.canonical_region_code
GROUP BY p.fiscal_year, p.canonical_region_code, r.canonical_name, p.lgu_type, p.accounting_standard;

CREATE VIEW IF NOT EXISTS v_lgu_yoy_financials AS
SELECT
    p.fiscal_year,
    l.lgu_id,
    l.lgu_type,
    l.canonical_name,
    l.province_name,
    p.reported_region_code,
    p.canonical_region_code,
    r.canonical_name AS canonical_region_name,
    p.accounting_standard,
    p.revenue_includes_transfers,
    p.has_submitted_fs,
    p.assets_php,
    p.liabilities_php,
    p.equity_php,
    p.revenue_php,
    p.expenses_php,
    p.net_financial_assistance_subsidy_php,
    p.net_other_non_operating_income_php,
    p.surplus_deficit_php,
    p.cash_beginning_php,
    p.net_cash_flow_php,
    p.cash_ending_php,
    p.source_file,
    p.source_page
FROM lgu_financial_profiles p
JOIN lgus l ON l.lgu_id = p.lgu_id
JOIN regions r ON r.region_code = p.canonical_region_code;

CREATE VIEW IF NOT EXISTS v_lgu_per_capita_financials AS
SELECT
    p.fiscal_year,
    l.lgu_id,
    l.lgu_type,
    l.canonical_name,
    l.province_name,
    l.psgc_code,
    l.income_class,
    l.city_class,
    p.canonical_region_code AS region_code,
    CASE
        WHEN p.fiscal_year <= 2017 THEN COALESCE(l.pop_2015, l.pop_2020, l.pop_2024)
        WHEN p.fiscal_year <= 2022 THEN COALESCE(l.pop_2020, l.pop_2024, l.pop_2015)
        ELSE COALESCE(l.pop_2024, l.pop_2020, l.pop_2015)
    END AS reference_population,
    p.assets_php,
    p.revenue_php,
    p.expenses_php,
    CASE
        WHEN (CASE
            WHEN p.fiscal_year <= 2017 THEN COALESCE(l.pop_2015, l.pop_2020, l.pop_2024)
            WHEN p.fiscal_year <= 2022 THEN COALESCE(l.pop_2020, l.pop_2024, l.pop_2015)
            ELSE COALESCE(l.pop_2024, l.pop_2020, l.pop_2015)
        END) > 0 AND p.assets_php IS NOT NULL
        THEN ROUND(p.assets_php / (CASE
            WHEN p.fiscal_year <= 2017 THEN COALESCE(l.pop_2015, l.pop_2020, l.pop_2024)
            WHEN p.fiscal_year <= 2022 THEN COALESCE(l.pop_2020, l.pop_2024, l.pop_2015)
            ELSE COALESCE(l.pop_2024, l.pop_2020, l.pop_2015)
        END), 2)
    END AS assets_per_capita_php,
    CASE
        WHEN (CASE
            WHEN p.fiscal_year <= 2017 THEN COALESCE(l.pop_2015, l.pop_2020, l.pop_2024)
            WHEN p.fiscal_year <= 2022 THEN COALESCE(l.pop_2020, l.pop_2024, l.pop_2015)
            ELSE COALESCE(l.pop_2024, l.pop_2020, l.pop_2015)
        END) > 0 AND p.revenue_php IS NOT NULL
        THEN ROUND(p.revenue_php / (CASE
            WHEN p.fiscal_year <= 2017 THEN COALESCE(l.pop_2015, l.pop_2020, l.pop_2024)
            WHEN p.fiscal_year <= 2022 THEN COALESCE(l.pop_2020, l.pop_2024, l.pop_2015)
            ELSE COALESCE(l.pop_2024, l.pop_2020, l.pop_2015)
        END), 2)
    END AS revenue_per_capita_php,
    CASE
        WHEN (CASE
            WHEN p.fiscal_year <= 2017 THEN COALESCE(l.pop_2015, l.pop_2020, l.pop_2024)
            WHEN p.fiscal_year <= 2022 THEN COALESCE(l.pop_2020, l.pop_2024, l.pop_2015)
            ELSE COALESCE(l.pop_2024, l.pop_2020, l.pop_2015)
        END) > 0 AND p.expenses_php IS NOT NULL
        THEN ROUND(p.expenses_php / (CASE
            WHEN p.fiscal_year <= 2017 THEN COALESCE(l.pop_2015, l.pop_2020, l.pop_2024)
            WHEN p.fiscal_year <= 2022 THEN COALESCE(l.pop_2020, l.pop_2024, l.pop_2015)
            ELSE COALESCE(l.pop_2024, l.pop_2020, l.pop_2015)
        END), 2)
    END AS expenses_per_capita_php
FROM lgu_financial_profiles p
JOIN lgus l ON l.lgu_id = p.lgu_id;

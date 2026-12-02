-- COA National Government Agencies (NGA) Annual Financial Reports Schema
-- SQLite & Cloudflare D1 compatible. Monetary values in exact Philippine Pesos (*_php).

PRAGMA foreign_keys = ON;

DROP VIEW IF EXISTS v_nga_agency_overview;
DROP TABLE IF EXISTS nga_prior_year_recs;
DROP TABLE IF EXISTS nga_audit_findings;
DROP TABLE IF EXISTS nga_audit_opinions;
DROP TABLE IF EXISTS nga_commitment_fees;
DROP TABLE IF EXISTS nga_overdraft_allotments;
DROP TABLE IF EXISTS nga_agency_schedules;
DROP TABLE IF EXISTS nga_agency_saaodb;
DROP TABLE IF EXISTS nga_dept_financial_summary;
DROP TABLE IF EXISTS nga_dept_fs_lines;
DROP TABLE IF EXISTS nga_agency_aliases;
DROP TABLE IF EXISTS nga_agencies;
DROP TABLE IF EXISTS nga_departments;
DROP TABLE IF EXISTS nga_source_reports;

CREATE TABLE nga_source_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    volume TEXT NOT NULL,
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    page_count INTEGER NOT NULL,
    accounting_standard TEXT NOT NULL,
    reported_unit TEXT NOT NULL,
    scale_factor INTEGER NOT NULL DEFAULT 1000,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(fiscal_year, volume)
);

CREATE TABLE nga_departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    canonical_name TEXT NOT NULL UNIQUE,
    short_code TEXT,
    category TEXT NOT NULL CHECK(category IN ('legislative', 'executive', 'constitutional', 'judiciary', 'sucs', 'other'))
);

CREATE TABLE nga_agencies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    department_id INTEGER NOT NULL REFERENCES nga_departments(id),
    canonical_name TEXT NOT NULL,
    acronym TEXT,
    agency_type TEXT NOT NULL DEFAULT 'attached_agency' CHECK(agency_type IN ('department_proper', 'attached_agency', 'suc', 'stand_alone', 'other')),
    region TEXT,
    office_address TEXT,
    UNIQUE(department_id, canonical_name)
);

CREATE TABLE nga_agency_aliases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agency_id INTEGER NOT NULL REFERENCES nga_agencies(id),
    raw_name TEXT NOT NULL UNIQUE,
    source TEXT NOT NULL
);

CREATE TABLE nga_dept_fs_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    statement_type TEXT NOT NULL CHECK(statement_type IN ('sfp', 'sfperf', 'scf', 'scbaa')),
    department_id INTEGER REFERENCES nga_departments(id),
    raw_dept_name TEXT NOT NULL,
    line_order INTEGER NOT NULL,
    section TEXT,
    line_item TEXT NOT NULL,
    is_total INTEGER NOT NULL DEFAULT 0,
    amount_php REAL,
    budget_original_php REAL,
    budget_final_php REAL,
    actual_php REAL,
    diff_php REAL,
    source_page INTEGER
);

CREATE TABLE nga_dept_financial_summary (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    department_id INTEGER REFERENCES nga_departments(id),
    raw_dept_name TEXT NOT NULL,
    total_assets_php REAL,
    current_assets_php REAL,
    non_current_assets_php REAL,
    total_liabilities_php REAL,
    current_liabilities_php REAL,
    non_current_liabilities_php REAL,
    net_assets_equity_php REAL,
    total_revenue_php REAL,
    total_operating_expenses_php REAL,
    surplus_current_ops_php REAL,
    net_assistance_subsidy_php REAL,
    surplus_deficit_php REAL,
    net_cash_operating_php REAL,
    net_cash_investing_php REAL,
    net_cash_financing_php REAL,
    cash_ending_php REAL,
    UNIQUE(fiscal_year, department_id)
);

CREATE TABLE nga_agency_saaodb (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    department_id INTEGER REFERENCES nga_departments(id),
    agency_id INTEGER REFERENCES nga_agencies(id),
    row_level TEXT NOT NULL CHECK(row_level IN ('grand_total', 'department', 'agency')),
    raw_dept_name TEXT NOT NULL,
    raw_name TEXT NOT NULL,
    appropriations_ps_php REAL,
    appropriations_mooe_php REAL,
    appropriations_finex_php REAL,
    appropriations_co_php REAL,
    appropriations_total_php REAL,
    allotments_ps_php REAL,
    allotments_mooe_php REAL,
    allotments_finex_php REAL,
    allotments_co_php REAL,
    allotments_total_php REAL,
    unreleased_appropriations_total_php REAL,
    obligations_covered_total_php REAL,
    obligations_overdraft_total_php REAL,
    obligations_total_php REAL,
    unobligated_allotments_total_php REAL,
    disbursements_total_php REAL,
    unpaid_obligations_total_php REAL,
    obligation_rate_pct REAL,
    disbursement_rate_pct REAL,
    source_page INTEGER
);

CREATE TABLE nga_agency_schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    department_id INTEGER REFERENCES nga_departments(id),
    agency_id INTEGER REFERENCES nga_agencies(id),
    row_level TEXT NOT NULL CHECK(row_level IN ('grand_total', 'department', 'agency')),
    raw_dept_name TEXT NOT NULL,
    raw_name TEXT NOT NULL,
    cash_total_php REAL,
    cash_on_hand_php REAL,
    cash_bank_local_php REAL,
    cash_bank_foreign_php REAL,
    cash_treasury_php REAL,
    cash_equivalents_php REAL,
    receivables_net_total_php REAL,
    receivables_loans_php REAL,
    receivables_lease_php REAL,
    receivables_inter_agency_php REAL,
    receivables_intra_agency_php REAL,
    receivables_other_php REAL,
    disallowances_charges_php REAL,
    advances_total_php REAL,
    advances_operating_php REAL,
    advances_payroll_php REAL,
    advances_sdo_php REAL,
    advances_officers_php REAL,
    ppe_total_php REAL,
    ppe_land_php REAL,
    ppe_infra_php REAL,
    ppe_buildings_php REAL,
    ppe_machinery_php REAL,
    ppe_transport_php REAL,
    ppe_cip_php REAL,
    financial_liabilities_total_php REAL,
    payables_php REAL,
    bills_bonds_loans_php REAL,
    tax_refunds_payable_php REAL,
    trust_liabilities_total_php REAL,
    revenue_total_php REAL,
    revenue_tax_php REAL,
    revenue_service_php REAL,
    revenue_business_php REAL,
    revenue_grants_php REAL,
    revenue_gains_php REAL,
    expenses_total_php REAL,
    expenses_ps_php REAL,
    expenses_mooe_php REAL,
    expenses_finex_php REAL,
    expenses_direct_php REAL,
    expenses_non_cash_php REAL
);

CREATE TABLE nga_overdraft_allotments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    department_id INTEGER REFERENCES nga_departments(id),
    agency_id INTEGER REFERENCES nga_agencies(id),
    raw_dept_name TEXT NOT NULL,
    raw_name TEXT NOT NULL,
    act_code TEXT,
    ps_php REAL,
    mooe_php REAL,
    finex_php REAL,
    co_php REAL,
    total_php REAL,
    source_page INTEGER
);

CREATE TABLE nga_commitment_fees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    section TEXT,
    creditor TEXT,
    availing_agency TEXT NOT NULL,
    agency_id INTEGER REFERENCES nga_agencies(id),
    project TEXT,
    loan_account TEXT,
    amount_php REAL,
    source_page INTEGER
);

CREATE TABLE nga_audit_opinions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    scope TEXT NOT NULL CHECK(scope IN ('ncr_cluster', 'regional_suc', 'regional_saa')),
    cluster_or_region TEXT NOT NULL,
    raw_agency_name TEXT NOT NULL,
    acronym TEXT,
    agency_id INTEGER REFERENCES nga_agencies(id),
    opinion TEXT NOT NULL CHECK(opinion IN ('Unmodified', 'Qualified', 'Adverse', 'Disclaimer')),
    reasons_text TEXT,
    reasons_count INTEGER NOT NULL DEFAULT 0,
    source_page INTEGER
);

CREATE TABLE nga_audit_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    scope TEXT NOT NULL CHECK(scope IN ('ncr_nga', 'regional_suc', 'regional_saa', 'common_financial')),
    category_no TEXT,
    category_title TEXT NOT NULL,
    raw_agency_name TEXT,
    agency_id INTEGER REFERENCES nga_agencies(id),
    project_or_fund TEXT,
    observation TEXT NOT NULL,
    recommendation TEXT,
    agency_count INTEGER,
    amount_php REAL,
    secondary_amount_php REAL,
    reported_amount_raw TEXT,
    source_page INTEGER
);

CREATE TABLE nga_prior_year_recs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fiscal_year INTEGER NOT NULL,
    scope TEXT NOT NULL CHECK(scope IN ('ncr_cluster', 'regional_suc', 'regional_saa')),
    cluster_or_region TEXT NOT NULL,
    raw_agency_name TEXT NOT NULL,
    agency_id INTEGER REFERENCES nga_agencies(id),
    total_recs INTEGER NOT NULL,
    implemented_closed INTEGER NOT NULL,
    not_implemented_total INTEGER NOT NULL,
    not_impl_reiterated INTEGER,
    not_impl_restated INTEGER,
    not_impl_not_reiterated INTEGER,
    implementation_rate_pct REAL,
    remarks TEXT,
    source_page INTEGER
);

CREATE INDEX idx_nga_fs_lines_dept ON nga_dept_fs_lines(fiscal_year, statement_type, department_id);
CREATE INDEX idx_nga_saaodb_agency ON nga_agency_saaodb(fiscal_year, agency_id, row_level);
CREATE INDEX idx_nga_sched_agency ON nga_agency_schedules(fiscal_year, agency_id, row_level);
CREATE INDEX idx_nga_opinions_agency ON nga_audit_opinions(fiscal_year, agency_id, opinion);
CREATE INDEX idx_nga_findings_agency ON nga_audit_findings(fiscal_year, agency_id, scope);
CREATE INDEX idx_nga_recs_agency ON nga_prior_year_recs(fiscal_year, agency_id);

CREATE VIEW v_nga_agency_overview AS
SELECT
    a.id AS agency_id,
    d.id AS department_id,
    d.canonical_name AS department_name,
    d.short_code AS department_code,
    d.category AS department_category,
    a.canonical_name AS agency_name,
    a.acronym AS agency_acronym,
    a.agency_type,
    a.region,
    a.office_address,
    COALESCE(s.fiscal_year, sc.fiscal_year, op.fiscal_year, pr.fiscal_year) AS fiscal_year,
    s.appropriations_total_php,
    s.allotments_total_php,
    s.obligations_total_php,
    s.disbursements_total_php,
    s.unobligated_allotments_total_php,
    s.unpaid_obligations_total_php,
    s.obligation_rate_pct,
    s.disbursement_rate_pct,
    sc.cash_total_php,
    sc.receivables_net_total_php,
    sc.disallowances_charges_php,
    sc.advances_total_php,
    sc.ppe_total_php,
    sc.financial_liabilities_total_php,
    sc.trust_liabilities_total_php,
    sc.revenue_total_php,
    sc.expenses_total_php,
    op.opinion AS audit_opinion,
    op.reasons_count AS modified_opinion_reasons_count,
    op.reasons_text AS modified_opinion_reasons,
    pr.total_recs AS prior_year_recs_total,
    pr.implemented_closed AS prior_year_recs_implemented,
    pr.not_implemented_total AS prior_year_recs_not_implemented,
    pr.implementation_rate_pct AS prior_year_recs_impl_rate_pct,
    COALESCE(f.findings_count, 0) AS audit_findings_count,
    COALESCE(f.findings_amount_php, 0) AS audit_findings_amount_php
FROM nga_agencies a
JOIN nga_departments d ON d.id = a.department_id
LEFT JOIN nga_agency_saaodb s
    ON s.agency_id = a.id AND s.row_level = 'agency'
LEFT JOIN nga_agency_schedules sc
    ON sc.agency_id = a.id AND sc.row_level = 'agency'
    AND (s.fiscal_year IS NULL OR sc.fiscal_year = s.fiscal_year)
LEFT JOIN nga_audit_opinions op
    ON op.agency_id = a.id
    AND (COALESCE(s.fiscal_year, sc.fiscal_year) IS NULL OR op.fiscal_year = COALESCE(s.fiscal_year, sc.fiscal_year))
LEFT JOIN nga_prior_year_recs pr
    ON pr.agency_id = a.id
    AND (COALESCE(s.fiscal_year, sc.fiscal_year, op.fiscal_year) IS NULL OR pr.fiscal_year = COALESCE(s.fiscal_year, sc.fiscal_year, op.fiscal_year))
LEFT JOIN (
    SELECT
        fiscal_year,
        agency_id,
        COUNT(*) AS findings_count,
        SUM(COALESCE(amount_php, 0)) AS findings_amount_php
    FROM nga_audit_findings
    WHERE agency_id IS NOT NULL
    GROUP BY fiscal_year, agency_id
) f
    ON f.agency_id = a.id
    AND (COALESCE(s.fiscal_year, sc.fiscal_year, op.fiscal_year, pr.fiscal_year) IS NULL OR f.fiscal_year = COALESCE(s.fiscal_year, sc.fiscal_year, op.fiscal_year, pr.fiscal_year));

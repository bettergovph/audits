import { useMemo, useState } from 'react';
import { ArrowRight, Download, ShieldCheck } from 'lucide-react';
import type { SourcesMethodologyData } from '../types';
import { downloadCsv, fmtInt, fmtPhpExact } from '../utils/format';

interface Props {
  data: SourcesMethodologyData | null;
  loading: boolean;
  onOpenSources: () => void;
  onOpenNgaYear: (yr: number) => void;
  onOpenLguYear: (yr: number) => void;
}

export function MethodologyTab({
  data,
  loading,
  onOpenSources,
  onOpenNgaYear,
  onOpenLguYear,
}: Props) {
  const [scopeFilter, setScopeFilter] = useState<'ALL' | 'NGA' | 'LGU'>('ALL');
  const [catFilter, setCatFilter] = useState<string>('ALL');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [yearFilter, setYearFilter] = useState<string>('ALL');

  const categories = useMemo(
    () => (data ? Array.from(new Set(data.checks.map((c) => c.category))) : []),
    [data]
  );

  const years = useMemo(
    () => (data ? Array.from(new Set(data.checks.map((c) => c.year))).sort((a, b) => b - a) : []),
    [data]
  );

  const filteredChecks = useMemo(() => {
    if (!data) return [];
    return data.checks.filter((c) => {
      if (scopeFilter !== 'ALL' && c.scope !== scopeFilter) return false;
      if (catFilter !== 'ALL' && c.category !== catFilter) return false;
      if (statusFilter !== 'ALL' && c.status !== statusFilter) return false;
      if (yearFilter !== 'ALL' && String(c.year) !== yearFilter) return false;
      return true;
    });
  }, [data, scopeFilter, catFilter, statusFilter, yearFilter]);

  const formatCheckValue = (v: number | string, kind: 'php' | 'count' | 'pct' | 'text') => {
    if (typeof v !== 'number') return v;
    if (kind === 'php') return fmtPhpExact(v);
    if (kind === 'pct') return `${v.toFixed(2)}%`;
    return fmtInt(v);
  };

  if (loading || !data) {
    return (
      <div className="card">
        <div className="card-body">Loading methodology &amp; automated quality checks ledger…</div>
      </div>
    );
  }

  const { summary } = data;

  return (
    <div>
      {/* In-Page Editorial Jump Bar */}
      <nav className="ed-anchor-bar" aria-label="Methodology sections">
        <a className="ed-anchor-pill" href="#meth-documents">Documents &amp; coverage</a>
        <a className="ed-anchor-pill" href="#meth-extraction">Reading the pages</a>
        <a className="ed-anchor-pill" href="#meth-normalization">Normalization &amp; schema</a>
        <a className="ed-anchor-pill" href="#meth-reconciliation">
          Quality checks ({summary.totalChecks})
        </a>
        <a className="ed-anchor-pill" href="#meth-limits">Limits &amp; known anomalies</a>
        <a className="ed-anchor-pill" href="#meth-disclaimer">Disclaimers</a>
      </nav>

      {/* SECTION 1: DOCUMENTS AND COVERAGE */}
      <section id="meth-documents" className="ed-section ed-prose">
        <div className="ed-section-head">
          <p className="ed-section-eyebrow">DOCUMENTS AND COVERAGE</p>
          <h2 className="ed-section-title">What is included across {summary.totalPdfs} official COA volumes</h2>
          <p className="ed-section-dek">
            Every figure in <code className="ed-code">audits.bettergov.ph</code> comes directly from the Commission on
            Audit&rsquo;s published Annual Financial Reports (AFRs) covering both National Government Agencies
            (CY 1997–2025) and Local Government Units (CY 2002–2025).
          </p>
        </div>

        <table className="ed-kv-table">
          <tbody>
            <tr>
              <th>Reports Covered</th>
              <td>
                <strong>{summary.totalPdfs} published COA AFR PDFs:</strong> {summary.ngaPdfs} National volumes ({summary.ngaYearsSpan}) + {summary.lguPdfs} Local Government volumes ({summary.lguYearsSpan}), totaling{' '}
                <strong>{fmtInt(summary.totalPdfPages)} pages</strong> ({summary.totalPdfSizeLabel}).
              </td>
            </tr>
            <tr>
              <th>National (NGA) Contents</th>
              <td>
                Department Statements of Financial Position, Financial Performance, Cash Flows &amp; SCBAA (Volume II / Volume I-B), Consolidated SAAODB Budget Execution matrices, Attached Agency Schedules, Part VI Audit Opinions, Part VII Audit Observations, and Part VIII Prior-Year Recommendation Scorecards (Volume I).
              </td>
            </tr>
            <tr>
              <th>Local (LGU) Contents</th>
              <td>
                Provinces, Cities, Municipalities, and Barangay city/municipal aggregates (Volume I / III / III-B), enriched with <strong>PSA PSGC Q2 2024</strong> codes, multi-census populations, and Volume II / Excerpts COA Audit Opinions &amp; Findings.
              </td>
            </tr>
            <tr>
              <th>Units &amp; Traceability</th>
              <td>
                All monetary amounts across Pre-NGAS (billions/millions), NGAS (thousands/exact), PPSAS (thousands), and IPSAS (thousands) are normalized to <strong>exact Philippine Pesos (₱)</strong>. Every database record retains its originating <code className="ed-code">source_page</code>.
              </td>
            </tr>
          </tbody>
        </table>
      </section>

      {/* SECTION 2: READING THE PAGES */}
      <section id="meth-extraction" className="ed-section ed-prose">
        <div className="ed-section-head">
          <p className="ed-section-eyebrow">READING THE PAGES</p>
          <h2 className="ed-section-title">How tables were extracted cleanly across four accounting eras</h2>
          <p className="ed-section-dek">
            Nearly three decades of COA reports span shifting publishing layouts, dual accounting books, and varying monetary scales. Each PDF edition uses layout-aware detectors rather than brittle regex scraping.
          </p>
        </div>

        <ul>
          <li>
            <strong>National Government (CY 1997–2025):</strong> Uses Poppler <code className="ed-code">pdftotext -layout</code> and XML bounding-box word coordinates (<code className="ed-code">-bbox-layout</code>) with right-edge column clustering (<code className="ed-code">x2</code> alignment) to extract wide 15-digit peso columns without digit splits. CY 1997–2000 parses Report Highlights, CY 2001 parses Condensed Department Statements (millions), CY 2002–2013 sums <em>National Government Books</em> + <em>Regular Agency Books</em> per department, and CY 2014–2025 reconstructs full PPSAS/IPSAS statements plus Vol I audit opinions, findings, and scorecards.
          </li>
          <li>
            <strong>Local Government Units (CY 2002–2025):</strong> Combines multi-page Part III schedule parsers for CY 2002–2007 (<code className="ed-code">Volume_III-B.pdf</code>), two-column Section 6 <em>Excerpts</em> reconstruction for CY 2008–2012 Provinces &amp; Cities, consolidated financial profiles (<code className="ed-code">Volume I</code> / <code className="ed-code">III</code>), and <code className="ed-code">Volume II</code> Part I audit opinions &amp; observations (CY 2017–2025).
          </li>
          <li>
            <strong>Zero Font-Encoding Loss:</strong> Across all {summary.totalCsvFiles} exported CSVs ({fmtInt(summary.totalCsvRows)} total rows), automated scans detect <strong>{summary.totalCidErrors} <code className="ed-code">(cid:...)</code> encoding errors</strong>.
          </li>
          <li>
            <strong>Verbatim PDF Proof:</strong> Every record-indexed PDF in both archives ({summary.recordSpotChecksPassed}/{summary.recordSpotChecksTotal}) was directly re-opened via <code className="ed-code">pdftotext</code> to prove extracted entity labels and reported figures appear verbatim on their cited <code className="ed-code">source_page</code>.
          </li>
        </ul>
      </section>

      {/* SECTION 3: NORMALIZATION & SCHEMA */}
      <section id="meth-normalization" className="ed-section ed-prose">
        <div className="ed-section-head">
          <p className="ed-section-eyebrow">NORMALIZATION AND SCHEMA</p>
          <h2 className="ed-section-title">Accounting regimes, regional boundaries, and core identities</h2>
          <p className="ed-section-dek">
            All historical figures preserve COA&rsquo;s published totals verbatim while mapping entities consistently across modern administrative and accounting structures.
          </p>
        </div>

        <ul>
          <li>
            <strong>Four Accounting Standards:</strong> <strong>Pre-NGAS</strong> (1997–2001), <strong>NGAS</strong> (2002–2013 NGA / 2002–2014 LGU), <strong>PPSAS</strong> (2014–2019 NGA / 2015–2019 LGU), and <strong>IPSAS</strong> (2020–2025), separating <em>Net Financial Assistance / Subsidy</em> (2020+) and <em>Other Non-Operating Items</em> from operating revenue.
          </li>
          <li>
            <strong>LGU Regional &amp; PSGC Normalization:</strong> Entities retain their COA reported region while mapping cleanly to the modern <strong>18-region structure</strong> (including <code className="ed-code">NIR</code> and <code className="ed-code">BARMM</code>) and <strong>PSA PSGC Q2 2024</strong> codes and census populations.
          </li>
          <li>
            <strong>Fundamental Accounting &amp; Budget Identities Tested:</strong> Every year is verified against both balance sheet conservation and national budget execution rules:
          </li>
        </ul>

        <div className="ed-formula-box">
          Balance Sheet Identity: Total Assets − Total Liabilities = Net Assets / Equity
          <br />
          SAAODB Budget Identity (NGA): Allotments − Total Obligations = Unobligated Allotments
        </div>
      </section>

      {/* SECTION 4: FULL-WIDTH AUTOMATED QUALITY CHECKS LEDGER */}
      <section id="meth-reconciliation" className="ed-section">
        <div className="ed-section-head">
          <p className="ed-section-eyebrow">QUALITY CHECKS AND PROVENANCE AUDIT</p>
          <h2 className="ed-section-title">
            {summary.totalChecks} automated cross-checks across PDFs, CSVs, SQLite, and Web JSON
          </h2>
          <p className="ed-section-dek">
            Every calendar year in both National (CY 1997–2025) and Local (CY 2002–2025) archives is verified
            end-to-end: SHA-256 PDF identity, verbatim <code className="ed-code">pdftotext</code> page spot-checks,
            department &amp; regional cross-foots, SAAODB budget execution, balance sheet accounting identities, CSV row
            parity, and published Web JSON totals.
          </p>
        </div>

        <div className="kpi-grid">
          <div className="kpi-card">
            <div className="kpi-header">
              <span>Total Quality Checks</span>
              <ShieldCheck size={16} color="#0b4fd9" />
            </div>
            <div className="kpi-value">{summary.totalChecks}</div>
            <div className="kpi-sub">
              <span>Across all {summary.totalPdfs} PDFs &amp; both DBs</span>
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-header">
              <span>Exact Matches</span>
              <span className="ed-recon-chip is-exact">EXACT</span>
            </div>
            <div className="kpi-value" style={{ color: '#006939' }}>
              {summary.checksExact}
            </div>
            <div className="kpi-sub">
              <span>Zero-variance / exact parity checks</span>
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-header">
              <span>Explained Variances</span>
              <span className="ed-recon-chip is-explained">EXPLAINED</span>
            </div>
            <div className="kpi-value" style={{ color: '#08286e' }}>
              {summary.checksExplained}
            </div>
            <div className="kpi-sub">
              <span>Documented COA PDF differences</span>
            </div>
          </div>

          <div className="kpi-card">
            <div className="kpi-header">
              <span>Direct PDF Spot-Checks</span>
              <span className={`ed-recon-chip ${summary.checksWarn === 0 ? 'is-exact' : 'is-warn'}`}>
                {summary.checksWarn} WARN
              </span>
            </div>
            <div className="kpi-value">
              {summary.spotChecksPassed}/{summary.totalPdfs}
            </div>
            <div className="kpi-sub">
              <span>{summary.recordSpotChecksPassed}/{summary.recordSpotChecksTotal} record pages verified verbatim</span>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                Reconciliation &amp; Provenance Ledger ({filteredChecks.length} of {summary.totalChecks} checks)
              </h3>
              <p className="card-subtitle">
                Filter by scope (NGA/LGU), audit category, status, or calendar year — click any year badge to open that year&rsquo;s report.
              </p>
            </div>
            <button
              type="button"
              className="btn"
              onClick={() =>
                downloadCsv(
                  'coa_provenance_cross_check_audit.csv',
                  [
                    'scope', 'year', 'category', 'check', 'left_label', 'left_value',
                    'right_label', 'right_value', 'value_kind', 'diff_text', 'status', 'note',
                  ],
                  filteredChecks.map((c) => [
                    c.scope, c.year, c.category, c.check, c.leftLabel, c.leftValue,
                    c.rightLabel, c.rightValue, c.valueKind, c.diffText, c.status, c.note,
                  ])
                )
              }
            >
              <Download size={14} /> Export Audit CSV ({filteredChecks.length})
            </button>
          </div>

          <div className="toolbar">
            <div className="pill-group" role="group" aria-label="Scope filter">
              <button
                type="button"
                className={`pill-btn ${scopeFilter === 'ALL' ? 'active' : ''}`}
                onClick={() => setScopeFilter('ALL')}
              >
                All ({summary.totalChecks})
              </button>
              <button
                type="button"
                className={`pill-btn ${scopeFilter === 'NGA' ? 'active' : ''}`}
                onClick={() => setScopeFilter('NGA')}
              >
                NGA ({data.checks.filter((c) => c.scope === 'NGA').length})
              </button>
              <button
                type="button"
                className={`pill-btn ${scopeFilter === 'LGU' ? 'active' : ''}`}
                onClick={() => setScopeFilter('LGU')}
              >
                LGU ({data.checks.filter((c) => c.scope === 'LGU').length})
              </button>
            </div>

            <select
              className="filter-select"
              aria-label="Filter by check category"
              value={catFilter}
              onChange={(e) => setCatFilter(e.target.value)}
            >
              <option value="ALL">All Categories ({summary.totalChecks})</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>

            <select
              className="filter-select"
              aria-label="Filter by check status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="ALL">All Statuses</option>
              <option value="EXACT">EXACT ({summary.checksExact})</option>
              <option value="EXPLAINED">EXPLAINED ({summary.checksExplained})</option>
              {summary.checksWarn > 0 && <option value="WARN">WARN ({summary.checksWarn})</option>}
            </select>

            <select
              className="filter-select"
              aria-label="Filter by year"
              value={yearFilter}
              onChange={(e) => setYearFilter(e.target.value)}
            >
              <option value="ALL">All Years (1997–2025)</option>
              {years.map((yr) => (
                <option key={yr} value={String(yr)}>
                  CY {yr}
                </option>
              ))}
            </select>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Scope</th>
                  <th>Year</th>
                  <th>Category</th>
                  <th>Check</th>
                  <th className="num">Primary Figure</th>
                  <th className="num">Cross-Check Figure</th>
                  <th className="num">Difference</th>
                  <th>Status</th>
                  <th>Audit Note</th>
                </tr>
              </thead>
              <tbody>
                {filteredChecks.map((c, idx) => (
                  <tr key={`${c.scope}-${c.year}-${c.category}-${idx}`}>
                    <td>
                      <span className={`badge ${c.scope === 'NGA' ? 'badge-nga' : 'badge-suc'}`}>
                        {c.scope}
                      </span>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="ed-subyear-btn"
                        disabled={c.scope === 'LGU' && c.year < 2002}
                        onClick={() => (c.scope === 'NGA' ? onOpenNgaYear(c.year) : onOpenLguYear(c.year))}
                      >
                        CY {c.year}
                      </button>
                    </td>
                    <td>
                      <span className="badge badge-other">{c.category}</span>
                    </td>
                    <td style={{ minWidth: 230 }}>
                      <div className="cell-primary" style={{ fontSize: 13 }}>
                        {c.check}
                      </div>
                      <div className="cell-secondary">
                        {c.leftLabel} vs. {c.rightLabel}
                      </div>
                    </td>
                    <td className="num">{formatCheckValue(c.leftValue, c.valueKind)}</td>
                    <td className="num">{formatCheckValue(c.rightValue, c.valueKind)}</td>
                    <td className="num" style={{ fontWeight: 600 }}>
                      {c.diffText}
                    </td>
                    <td>
                      <span
                        className={`ed-recon-chip ${
                          c.status === 'EXACT'
                            ? 'is-exact'
                            : c.status === 'EXPLAINED'
                            ? 'is-explained'
                            : 'is-warn'
                        }`}
                      >
                        {c.status}
                      </span>
                    </td>
                    <td style={{ fontSize: 12, color: 'var(--ed-ink-2)', maxWidth: 340, lineHeight: 1.45 }}>
                      {c.note}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* SECTION 5: LIMITS & KNOWN ANOMALIES */}
      <section id="meth-limits" className="ed-section ed-prose">
        <div className="ed-section-head">
          <p className="ed-section-eyebrow">LIMITS AND KNOWN ANOMALIES</p>
          <h2 className="ed-section-title">Documented COA PDF caveats &amp; source anomalies</h2>
          <p className="ed-section-dek">
            Cross-checking 53 National and 47 Local COA AFR volumes surfaced structural quirks in historical PDFs. We preserve COA&rsquo;s published figures verbatim and log each anomaly cleanly.
          </p>
        </div>

        <ul>
          <li>
            <strong>CY 2014–2025 NGA Exact Reconciliation vs. Pre-PPSAS Regimes:</strong> All 12 modern PPSAS/IPSAS NGA years reconcile to <strong>0.000%</strong> department assets variance, and CY 2016–2025 SAAODB Allotments reconcile to <strong>0.000%</strong> (<code className="ed-code">+0.156%</code> in 2017 due to an unallocated footnote row). In CY 2011 Vol I-B, the Department of Finance summary column was missed (<code className="ed-code">-64.37%</code> variance on summary cards while granular DOF lines remain extracted). In CY 2005, 2007, and 2008, summed department figures combine NG + RA Books whereas COA&rsquo;s printed header total shows NG Books only.
          </li>
          <li>
            <strong>LGU BARMM Regional Government &amp; Component Units (CY 2021–2022 Cross-Foot):</strong> In CY 2021–2022, COA included the autonomous <code className="ed-code">regional_gov</code> (BARMM) and <code className="ed-code">component_unit</code> totals inside its printed LGU summary table, causing a <code className="ed-code">-4.5%</code> to <code className="ed-code">-5.0%</code> gap against Province + City + Municipality entity sums while matching <code className="ed-code">years/*.json</code> cleanly.
          </li>
          <li>
            <strong>LGU Section 6 Excerpts (CY 2008–2010 &amp; 2012):</strong> COA omitted national summary totals for Provinces and Cities in CY 2008–2010 <code className="ed-code">regional_summary_totals</code>; individual Provinces &amp; Cities were reconstructed from narrative Excerpts while municipality totals match published Grand Totals identically in 2009–2010.
          </li>
          <li>
            <strong>Scanned Errata Volumes (<code className="ed-code">2019_Errata_I.pdf</code> &amp; <code className="ed-code">2021_Errata_I.pdf</code>):</strong> COA published both errata supplements as image-only scans without an embedded OCR text layer; both are hashed, cataloged, and page-verified in Sources.
          </li>
        </ul>
      </section>

      {/* SECTION 6: DISCLAIMERS */}
      <section id="meth-disclaimer" className="ed-section ed-prose">
        <div className="ed-section-head">
          <p className="ed-section-eyebrow">DISCLAIMERS</p>
          <h2 className="ed-section-title">Independence, accuracy &amp; primary attribution</h2>
        </div>

        <div className="ed-callout-aside">
          <h3>Civic Transparency Notice</h3>
          <p>
            All figures originate exclusively from official Commission on Audit (COA) Annual Financial Reports.
            <code className="ed-code">audits.bettergov.ph</code> normalizes units to Philippine Pesos (₱) and links
            historical entities across administrative changes without altering COA&rsquo;s reported figures or audit
            conclusions.
          </p>
          <p>
            For legal, procurement, or official audit reliance, always inspect the original COA PDF volume and
            confirm its SHA-256 fingerprint on the Data Sources page.
          </p>
          <div style={{ marginTop: 14 }}>
            <button type="button" className="btn btn-primary" onClick={onOpenSources}>
              Inspect All {summary.totalPdfs} Source PDFs &amp; Checksums <ArrowRight size={14} />
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}

export function MethodologyTab() {
  return (
    <div>
      <div className="card" style={{ marginBottom: 22 }}>
        <div className="card-header">
          <h2 className="card-title">National Government Agencies (NGA) Reconstruction &amp; Verification (CY 1997–2025)</h2>
        </div>
        <div className="card-body" style={{ maxWidth: 920, lineHeight: 1.7, color: 'var(--ed-ink-2)' }}>
          <p>
            Across <strong>29 fiscal years</strong> (53 PDF volumes from the Commission on Audit), the NGA pipeline reconstructs
            department-level financial statements, agency budget execution, balance sheet schedules, and audit findings,
            normalizing all monetary amounts to exact <strong>Philippine Pesos (₱)</strong>.
          </p>

          <h3>1. Four Reporting Regimes (Pre-NGAS → NGAS → PPSAS → IPSAS)</h3>
          <ul>
            <li><strong>CY 1997–2001 (Pre-NGAS)</strong>: 1997–2000 national headline balance sheets and operations extracted from <em>Report Highlights</em>; 2001 parsed from <em>Condensed Balance Sheet By Department</em> and <em>Statement of Operations By Department</em> (scaled from million pesos).</li>
            <li><strong>CY 2002–2013 (NGAS)</strong>: Parsed from <code>Volume I-B</code> using right-aligned column coordinate detection. For 2002–2008 where COA split statements into <em>National Government Books</em> and <em>Regular Agency Books</em>, both books are summed per department; for 2009–2013 combined department statements are extracted alongside cash flow statements.</li>
            <li><strong>CY 2014–2019 (PPSAS)</strong>: Consolidated Statements of Financial Position, Financial Performance, Cash Flows, SCBAA (<code>Volume II</code>), plus Consolidated SAAODB, Schedule 4 (Overdrafts), Schedule 21 (Commitment Fees), and Part VIII Agency Schedules starting 2016.</li>
            <li><strong>CY 2020–2025 (IPSAS)</strong>: Full Volume II extraction plus Volume I Part VI Audit Opinions (<em>Unqualified</em> normalized with <em>Unmodified</em>), Part VII Structured Audit Observations, Part VIII Prior-Year Recommendation Scorecards, and Annex A Agency Directory.</li>
          </ul>

          <h3>2. Automated Cross-Foot Verification &amp; Known Caveats</h3>
          <ul>
            <li><strong>100% Modern Reconciliation (CY 2014–2025)</strong>: Summed department Total Assets reconcile to <strong>0.000%</strong> variance against published PDF Grand Totals across all 12 PPSAS/IPSAS years; SAAODB Allotments reconcile to <strong>0.000%</strong> (≤ 0.156% in 2017) across 2016–2025.</li>
            <li><strong>Historical Format Caveats</strong>: In <code>CY 2011</code>, the Department of Finance Balance Sheet summary column was missed (<code>-64.4%</code> variance vs. Grand Total); in <code>2005/2007/2008</code>, combined NG+RA department totals appear higher than NG-Books-only Grand Total rows; in <code>2002–2004</code>, granular line items are preserved while top-level summary asset totals were not matched into summary cards.</li>
          </ul>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <h2 className="card-title">Local Government Units (LGU) Reconstruction &amp; Normalization (CY 2002–2025)</h2>
        </div>
        <div className="card-body" style={{ maxWidth: 920, lineHeight: 1.7, color: 'var(--ed-ink-2)' }}>
          <p>
            Across 24 annual audit cycles (47 PDF volumes from the Commission on Audit), local government financial statements
            underwent three accounting standards, two reporting unit changes, and multiple regional boundary shifts. Every figure in
            this portal has been normalized to exact <strong>Philippine Pesos (₱)</strong> so residents can compare their locality fairly
            across decades.
          </p>

          <h3>1. Three Accounting Standards (NGAS → PPSAS → IPSAS)</h3>
          <ul>
            <li><strong>CY 2002–2007 (NGAS Aggregate Schedules)</strong>: Extracted from <code>Volume_III-B.pdf</code> multi-page Balance Sheet, Income &amp; Expenses, and Cash Flow schedules — preserving granular line items (Cash, Receivables, PPE, IRA, Property Tax, Personal Services, MOOE, and Operating/Investing/Financing Cash Flows).</li>
            <li><strong>CY 2008–2014 (NGAS Financial Profiles &amp; Excerpts)</strong>: Municipalities appear in consolidated tables (with exact pesos in 2008–2010 &amp; 2012, and thousand pesos in 2011 &amp; 2013–2014); 2008–2010 &amp; 2012 Provinces and Cities were reconstructed from Section 6 two-column <em>Excerpts</em>.</li>
            <li><strong>CY 2015–2019 (PPSAS)</strong>: Terminology shifts from Income/Net Income to Revenue/Surplus; Transfers &amp; Subsidies remain inside Revenue.</li>
            <li><strong>CY 2020–2025 (IPSAS)</strong>: COA separates <em>Net Financial Assistance / Subsidy</em> (2020+) and <em>Net Other Non-Operating Income</em> (2025) outside Operating Revenue.</li>
          </ul>

          <h3>2. Regional Boundary Normalization</h3>
          <p>
            To avoid artificial year-on-year drops or spikes when regions split or merged, every entity retains its historical COA reported region
            and maps cleanly to the current <strong>18-region structure</strong> (<code>NCR</code>, <code>CAR</code>, <code>R01–R13</code>,
            <code>NIR</code> for Negros Occidental, Negros Oriental &amp; Siquijor, and <code>BARMM</code>).
          </p>

          <h3>3. PSA PSGC Q2 2024 &amp; Audit Opinions</h3>
          <ul>
            <li>Matched <strong>82 / 82 (100%)</strong> active provinces, <strong>149 / 149 (100%)</strong> active cities, and <strong>1,491 / 1,493 (99.9%)</strong> active municipalities to official PSGC codes, income classes, city classifications (<code>HUC</code>, <code>ICC</code>, <code>CC</code>), and 2015/2020/2024 census populations.</li>
            <li>Audited opinions cover <strong>2008–2010 &amp; 2012</strong> (Provinces/Cities) and <strong>2018–2025</strong> (all LGUs via <code>Volume_II.pdf</code> Part I), normalizing legacy <em>Unqualified</em> labels alongside modern <em>Unmodified</em> labels.</li>
          </ul>
        </div>
      </div>
    </div>
  );
}

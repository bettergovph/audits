export function MethodologyTab() {
  return (
    <div>
      <div className="card">
        <div className="card-header">
          <h2 className="card-title">How COA LGU Financial Statements Were Reconstructed &amp; Normalized (CY 2002–2025)</h2>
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

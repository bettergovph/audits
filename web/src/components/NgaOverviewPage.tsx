import { useEffect, useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  ArrowRight,
  Building2,
  CheckCircle2,
  Info,
  Landmark,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react';
import type { NgaOverviewData, NgaYearBundle } from '../types';
import { fmtInt, fmtPct, fmtPhpCompact } from '../utils/format';

interface Props {
  loadNgaOverview: () => Promise<NgaOverviewData | null>;
  loadNgaYear: (year: number) => Promise<NgaYearBundle | null>;
  onOpenYear: (year: number) => void;
  onOpenDepartments: () => void;
  onOpenDepartment: (slug: string, year?: number) => void;
  onJumpMethodology: () => void;
}

type TrendMode = 'balance' | 'budget' | 'performance';
type OversightMode = 'opinions' | 'findings';
type SpotlightMode = 'allotments' | 'assets' | 'expenses';

const QUICK_YEARS = [2025, 2024, 2023, 2022, 2020, 2016, 2010, 2001];

export function NgaOverviewPage({
  loadNgaOverview,
  loadNgaYear,
  onOpenYear,
  onOpenDepartments,
  onOpenDepartment,
  onJumpMethodology,
}: Props) {
  const [overview, setOverview] = useState<NgaOverviewData | null>(null);
  const [latestBundle, setLatestBundle] = useState<NgaYearBundle | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [trendMode, setTrendMode] = useState<TrendMode>('balance');
  const [oversightMode, setOversightMode] = useState<OversightMode>('opinions');
  const [spotlightMode, setSpotlightMode] = useState<SpotlightMode>('allotments');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setLoadError(null);
    Promise.all([loadNgaOverview(), loadNgaYear(2025)])
      .then(([ov, y25]) => {
        if (cancelled) return;
        if (!ov) {
          setLoadError('National Government overview dataset is unavailable.');
        }
        setOverview(ov);
        setLatestBundle(y25);
        setLoading(false);
      })
      .catch((err) => {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : 'Failed to load National Government overview');
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [loadNgaOverview, loadNgaYear]);

  const stats = useMemo(() => {
    if (!overview || overview.years.length === 0) return null;
    const asc = overview.years.slice().sort((a, b) => a.year - b.year);
    const y2025 = asc.find((y) => y.year === 2025) ?? asc[asc.length - 1];
    const y1997 = asc.find((y) => y.year === 1997) ?? asc[0];
    const span = Math.max(1, y2025.year - y1997.year);
    const assetsCagr =
      y1997.assets > 0 && y2025.assets > 0
        ? (Math.pow(y2025.assets / y1997.assets, 1 / span) - 1) * 100
        : null;
    const obligRate =
      y2025.allotments > 0 ? (y2025.obligations / y2025.allotments) * 100 : null;
    const unmodPct =
      y2025.opinionsTotal > 0 ? (y2025.opinionsUnmodified / y2025.opinionsTotal) * 100 : null;

    return {
      asc,
      y2025,
      y1997,
      assetsCagr,
      obligRate,
      unmodPct,
    };
  }, [overview]);

  const balanceSeries = useMemo(() => {
    if (!stats) return [];
    return stats.asc.map((r) => ({
      year: String(r.year),
      std: r.accountingStandard,
      Assets: r.assets > 0 ? Number((r.assets / 1e12).toFixed(2)) : null,
      Liabilities: r.liabilities > 0 ? Number((r.liabilities / 1e12).toFixed(2)) : null,
      Revenue: r.revenue > 0 ? Number((r.revenue / 1e12).toFixed(2)) : null,
      Expenses: r.expenses > 0 ? Number((r.expenses / 1e12).toFixed(2)) : null,
    }));
  }, [stats]);

  const budgetSeries = useMemo(() => {
    if (!stats) return [];
    return stats.asc
      .filter((r) => r.allotments > 0)
      .map((r) => ({
        year: String(r.year),
        Allotments: Number((r.allotments / 1e12).toFixed(2)),
        Obligations: Number((r.obligations / 1e12).toFixed(2)),
        Disbursements: Number((r.disbursements / 1e12).toFixed(2)),
      }));
  }, [stats]);

  const oversightSeries = useMemo(() => {
    if (!stats) return [];
    return stats.asc
      .filter((r) => r.opinionsTotal > 0 || r.findingsTotal > 0 || r.priorRecsTotal > 0)
      .map((r) => ({
        year: String(r.year),
        Unmodified: r.opinionsUnmodified,
        Qualified: r.opinionsQualified,
        Adverse: r.opinionsAdverse,
        Disclaimer: r.opinionsDisclaimer,
        Findings: r.findingsTotal,
        PriorRecs: r.priorRecsTotal,
      }));
  }, [stats]);

  const spotlightDepts = useMemo(() => {
    if (!latestBundle) return [];
    return latestBundle.departments
      .slice()
      .sort((a, b) => (b[spotlightMode] ?? -Infinity) - (a[spotlightMode] ?? -Infinity))
      .slice(0, 12);
  }, [latestBundle, spotlightMode]);

  if (loading) {
    return (
      <div className="card">
        <div className="card-body">Loading 29-year National Government Agencies (NGA) overview…</div>
      </div>
    );
  }

  if (loadError || !overview || !stats) {
    return (
      <div className="ed-scope-banner" style={{ borderLeftColor: 'var(--ed-red)' }}>
        <strong>Unable to load National Government overview:</strong> {loadError ?? 'Dataset unavailable.'}
      </div>
    );
  }

  const { y2025, y1997, assetsCagr, obligRate, unmodPct } = stats;

  return (
    <div>
      {/* Editorial Hero Masthead */}
      <section className="ed-masthead nga-masthead" style={{ marginTop: 22 }}>
        <div className="ed-masthead-inner">
          <div className="ed-masthead-meta">
            <span>Republic of the Philippines · Commission on Audit Archive</span>
            <span>CY 1997–2025 · 53 National Audit Volumes Normalized · {overview.availableYears.length} Fiscal Years</span>
          </div>
          <h1 className="ed-masthead-title">
            National Government Finances Across Three Decades
          </h1>
          <p className="ed-masthead-lede">
            Explore reconstructed Balance Sheets, Financial Performance, Budget Execution (SAAODB), Agency Schedules,
            Audit Opinions, Findings, and Prior-Year Recommendations across Philippine Executive, Legislative, Judicial,
            and Constitutional Departments.
          </p>

          <div style={{ display: 'flex', alignItems: 'center', gap: 14, flexWrap: 'wrap', marginTop: 18 }}>
            <button
              type="button"
              className="btn btn-primary"
              onClick={() => onOpenYear(y2025.year)}
            >
              Explore CY {y2025.year} Full Report <ArrowRight size={15} />
            </button>
            <div className="quick-pills" style={{ marginTop: 0 }}>
              <span className="mono" style={{ fontSize: 10.5, letterSpacing: '0.1em', textTransform: 'uppercase', opacity: 0.85 }}>
                Jump to Year:
              </span>
              {QUICK_YEARS.filter((yr) => overview.availableYears.includes(yr)).map((yr) => (
                <button
                  key={yr}
                  type="button"
                  className="quick-pill"
                  onClick={() => onOpenYear(yr)}
                >
                  CY {yr}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Standards Coverage Banner */}
      <div className="ed-scope-banner">
        <Info size={16} color="#0b4fd9" style={{ flexShrink: 0, marginTop: 2 }} />
        <div>
          <strong>29-Year National Government Archive (CY 1997–2025):</strong> Harmonizes four accounting regimes —{' '}
          <strong>Pre-NGAS</strong> (1997–2000 Highlights &amp; 2001 Condensed Statements),{' '}
          <strong>NGAS</strong> (2002–2013, combining NG Books &amp; RA Books),{' '}
          <strong>PPSAS</strong> (2014–2019), and <strong>IPSAS</strong> (2020–2025).{' '}
          All 12 modern years (2014–2025) reconcile to <strong>0.000%</strong> department assets variance; pre-2016 years do not include consolidated agency SAAODB matrices.{' '}
          <button type="button" className="nga-inline-link" onClick={onJumpMethodology}>
            Read full NGA methodology →
          </button>
        </div>
      </div>

      {/* Executive KPI Grid */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-header">
            <span>CY {y2025.year} NG Total Assets</span>
            <Landmark size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(y2025.assets)}</div>
          <div className="kpi-sub">
            <span className="delta-up">
              {assetsCagr != null ? `+${assetsCagr.toFixed(1)}% CAGR` : '—'} ({y1997.year}–{y2025.year})
            </span>
            <span>Liabilities: {fmtPhpCompact(y2025.liabilities)}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>CY {y2025.year} Budget Allotments</span>
            <Building2 size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(y2025.allotments)}</div>
          <div className="kpi-sub">
            <span>Obligated: {obligRate != null ? fmtPct(obligRate) : '—'}</span>
            <span>Disbursed: {fmtPhpCompact(y2025.disbursements)}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>CY {y2025.year} Revenue &amp; Expenses</span>
            <TrendingUp size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(y2025.revenue)}</div>
          <div className="kpi-sub">
            <span>Expenses: {fmtPhpCompact(y2025.expenses)}</span>
            <span className="delta-down">Net: {fmtPhpCompact(y2025.surplusDeficit)}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>CY {y2025.year} COA Audit Opinions</span>
            <ShieldCheck size={15} color="#006939" />
          </div>
          <div className="kpi-value">{fmtInt(y2025.opinionsTotal)}</div>
          <div className="kpi-sub">
            <span className="delta-up">
              {fmtInt(y2025.opinionsUnmodified)} Unmodified ({unmodPct != null ? fmtPct(unmodPct) : '—'})
            </span>
            <span>
              {fmtInt(y2025.findingsTotal)} findings · {fmtInt(y2025.priorRecsTotal)} prior-yr recs
            </span>
          </div>
        </div>
      </div>

      {/* Longitudinal Trajectory Charts */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">National Government Trajectory (₱ Trillions)</h2>
              <p className="card-subtitle">
                {trendMode === 'balance'
                  ? 'Consolidated Assets & Liabilities across Pre-NGAS, NGAS, PPSAS & IPSAS.'
                  : trendMode === 'budget'
                  ? 'Consolidated Allotments, Obligations & Disbursements (CY 2016–2025 SAAODB).'
                  : 'Operating Revenue vs. Total Operating Expenses across reported years.'}
              </p>
            </div>
            <div className="pill-group">
              <button
                type="button"
                className={`pill-btn ${trendMode === 'balance' ? 'active' : ''}`}
                onClick={() => setTrendMode('balance')}
              >
                Assets &amp; Liab
              </button>
              <button
                type="button"
                className={`pill-btn ${trendMode === 'budget' ? 'active' : ''}`}
                onClick={() => setTrendMode('budget')}
              >
                Budget (SAAODB)
              </button>
              <button
                type="button"
                className={`pill-btn ${trendMode === 'performance' ? 'active' : ''}`}
                onClick={() => setTrendMode('performance')}
              >
                Rev &amp; Exp
              </button>
            </div>
          </div>
          <div className="card-body" style={{ height: 340 }}>
            <ResponsiveContainer width="100%" height="100%">
              {trendMode === 'budget' ? (
                <BarChart data={budgetSeries} margin={{ top: 10, right: 14, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf5" />
                  <XAxis dataKey="year" style={{ fontSize: 11 }} />
                  <YAxis tickFormatter={(v) => `₱${v}T`} style={{ fontSize: 11 }} />
                  <Tooltip formatter={(val) => [`₱${Number(val).toFixed(2)}T`, undefined]} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Allotments" fill="#0b4fd9" />
                  <Bar dataKey="Obligations" fill="#4a6b5a" />
                  <Bar dataKey="Disbursements" fill="#b8893a" />
                </BarChart>
              ) : (
                <AreaChart data={balanceSeries} margin={{ top: 10, right: 14, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf5" />
                  <XAxis dataKey="year" style={{ fontSize: 11 }} />
                  <YAxis tickFormatter={(v) => `₱${v}T`} style={{ fontSize: 11 }} />
                  <Tooltip formatter={(val) => [val != null ? `₱${Number(val).toFixed(2)}T` : 'n/a', undefined]} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <ReferenceLine x="2002" stroke="#8a96a8" strokeDasharray="3 3" label={{ value: 'NGAS', position: 'top', fontSize: 10, fill: '#6b778c' }} />
                  <ReferenceLine x="2014" stroke="#8a96a8" strokeDasharray="3 3" label={{ value: 'PPSAS', position: 'top', fontSize: 10, fill: '#6b778c' }} />
                  <ReferenceLine x="2020" stroke="#0b4fd9" strokeDasharray="3 3" label={{ value: 'IPSAS', position: 'top', fontSize: 10, fill: '#0b4fd9' }} />
                  {trendMode === 'balance' ? (
                    <>
                      <Area type="monotone" dataKey="Assets" stroke="#0b4fd9" fill="#0b4fd9" fillOpacity={0.14} strokeWidth={2} connectNulls />
                      <Area type="monotone" dataKey="Liabilities" stroke="#c8102e" fill="#c8102e" fillOpacity={0.08} strokeWidth={2} connectNulls />
                    </>
                  ) : (
                    <>
                      <Area type="monotone" dataKey="Revenue" stroke="#006939" fill="#006939" fillOpacity={0.14} strokeWidth={2} connectNulls />
                      <Area type="monotone" dataKey="Expenses" stroke="#b8893a" fill="#b8893a" fillOpacity={0.10} strokeWidth={2} connectNulls />
                    </>
                  )}
                </AreaChart>
              )}
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">COA Audit Oversight (CY 2015–2025)</h2>
              <p className="card-subtitle">
                {oversightMode === 'opinions'
                  ? 'Annual agency-level audit opinion distribution (Unmodified vs. Modified).'
                  : 'Structured audit observation rows and prior-year recommendation scorecards.'}
              </p>
            </div>
            <div className="pill-group">
              <button
                type="button"
                className={`pill-btn ${oversightMode === 'opinions' ? 'active' : ''}`}
                onClick={() => setOversightMode('opinions')}
              >
                Opinions
              </button>
              <button
                type="button"
                className={`pill-btn ${oversightMode === 'findings' ? 'active' : ''}`}
                onClick={() => setOversightMode('findings')}
              >
                Findings &amp; Recs
              </button>
            </div>
          </div>
          <div className="card-body" style={{ height: 340 }}>
            <ResponsiveContainer width="100%" height="100%">
              {oversightMode === 'opinions' ? (
                <BarChart data={oversightSeries} margin={{ top: 10, right: 14, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf5" />
                  <XAxis dataKey="year" style={{ fontSize: 11 }} />
                  <YAxis style={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Unmodified" stackId="op" fill="#006939" />
                  <Bar dataKey="Qualified" stackId="op" fill="#b8893a" />
                  <Bar dataKey="Adverse" stackId="op" fill="#c8102e" />
                  <Bar dataKey="Disclaimer" stackId="op" fill="#5e6b7c" />
                </BarChart>
              ) : (
                <BarChart data={oversightSeries} margin={{ top: 10, right: 14, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf5" />
                  <XAxis dataKey="year" style={{ fontSize: 11 }} />
                  <YAxis style={{ fontSize: 11 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Findings" name="Audit Findings Rows" fill="#c8102e" />
                  <Bar dataKey="PriorRecs" name="Prior-Year Rec Agencies" fill="#0b4fd9" />
                </BarChart>
              )}
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Top Departments Spotlight */}
      {spotlightDepts.length > 0 && (
        <div className="card" style={{ marginBottom: 22 }}>
          <div className="card-header">
            <div>
              <h2 className="card-title">CY {y2025.year} Top National Departments</h2>
              <p className="card-subtitle">
                Leading Executive, Legislative, Judicial, and Constitutional entities ranked by{' '}
                {spotlightMode === 'allotments' ? 'SAAODB allotments' : spotlightMode === 'assets' ? 'total assets' : 'operating expenses'}.
              </p>
            </div>
            <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
              <div className="pill-group">
                <button
                  type="button"
                  className={`pill-btn ${spotlightMode === 'allotments' ? 'active' : ''}`}
                  onClick={() => setSpotlightMode('allotments')}
                >
                  Allotments
                </button>
                <button
                  type="button"
                  className={`pill-btn ${spotlightMode === 'assets' ? 'active' : ''}`}
                  onClick={() => setSpotlightMode('assets')}
                >
                  Total Assets
                </button>
                <button
                  type="button"
                  className={`pill-btn ${spotlightMode === 'expenses' ? 'active' : ''}`}
                  onClick={() => setSpotlightMode('expenses')}
                >
                  Expenses
                </button>
              </div>
              <button
                type="button"
                className="btn"
                onClick={onOpenDepartments}
              >
                All {latestBundle?.departments.length ?? y2025.departmentCount} Departments <ArrowRight size={14} />
              </button>
            </div>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Department / Office</th>
                  <th className="num">Agencies</th>
                  <th className="num">Allotments</th>
                  <th className="num">Obligated %</th>
                  <th className="num">Total Assets</th>
                  <th className="num">Op. Expenses</th>
                  <th className="num">Opinions (UM/Tot)</th>
                </tr>
              </thead>
              <tbody>
                {spotlightDepts.map((d) => {
                  const opTot =
                    d.opinions.Unmodified + d.opinions.Qualified + d.opinions.Adverse + d.opinions.Disclaimer;
                  return (
                    <tr
                      key={d.id}
                      className="clickable"
                      onClick={() => onOpenDepartment(d.code.toLowerCase(), y2025.year)}
                    >
                      <td>
                        <div className="cell-primary">
                          <span className="badge badge-nga" style={{ marginRight: 8 }}>{d.code}</span>
                          {d.name}
                        </div>
                      </td>
                      <td className="num">{fmtInt(d.agencyCount)}</td>
                      <td className="num" style={{ fontWeight: spotlightMode === 'allotments' ? 700 : 400 }}>
                        {fmtPhpCompact(d.allotments)}
                      </td>
                      <td className="num">{fmtPct(d.obligationRatePct)}</td>
                      <td className="num" style={{ fontWeight: spotlightMode === 'assets' ? 700 : 400 }}>
                        {fmtPhpCompact(d.assets)}
                      </td>
                      <td className="num" style={{ fontWeight: spotlightMode === 'expenses' ? 700 : 400 }}>
                        {fmtPhpCompact(d.expenses)}
                      </td>
                      <td className="num">
                        {opTot > 0 ? `${d.opinions.Unmodified} / ${opTot}` : '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Full 29-Year National Archive Table */}
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">All 29 Fiscal Years (CY 1997–2025)</h2>
            <p className="card-subtitle">Click any calendar year to inspect department statements, agencies, findings, and schedules.</p>
          </div>
          <span style={{ fontSize: 12, color: 'var(--ed-ink-3)' }}>
            Updated {overview.generatedAt.slice(0, 10)}
          </span>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Year</th>
                <th>Standard</th>
                <th className="num">Depts</th>
                <th className="num">Agencies</th>
                <th className="num">Assets</th>
                <th className="num">Liabilities</th>
                <th className="num">Revenue</th>
                <th className="num">Allotments</th>
                <th className="num">Opinions (UM/Tot)</th>
                <th className="num">Findings</th>
                <th className="num">FS Diff</th>
              </tr>
            </thead>
            <tbody>
              {overview.years.map((r) => (
                <tr
                  key={r.year}
                  className="clickable"
                  onClick={() => onOpenYear(r.year)}
                >
                  <td>
                    <strong style={{ color: 'var(--ed-navy)' }}>CY {r.year}</strong>
                  </td>
                  <td>
                    <span className="badge badge-nga">{r.accountingStandard}</span>
                  </td>
                  <td className="num">{fmtInt(r.departmentCount)}</td>
                  <td className="num">{r.agencyCount > 0 ? fmtInt(r.agencyCount) : '—'}</td>
                  <td className="num" style={{ fontWeight: 600 }}>
                    {r.assets > 0 ? fmtPhpCompact(r.assets) : '—'}
                  </td>
                  <td className="num">{r.liabilities > 0 ? fmtPhpCompact(r.liabilities) : '—'}</td>
                  <td className="num">{r.revenue > 0 ? fmtPhpCompact(r.revenue) : '—'}</td>
                  <td className="num">{r.allotments > 0 ? fmtPhpCompact(r.allotments) : '—'}</td>
                  <td className="num">
                    {r.opinionsTotal > 0 ? `${fmtInt(r.opinionsUnmodified)} / ${fmtInt(r.opinionsTotal)}` : '—'}
                  </td>
                  <td className="num">{r.findingsTotal > 0 ? fmtInt(r.findingsTotal) : '—'}</td>
                  <td className="num">
                    {r.deptFsAssetsDiffPct != null ? (
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                        {Math.abs(r.deptFsAssetsDiffPct) < 0.01 && <CheckCircle2 size={12} color="#006939" />}
                        {r.deptFsAssetsDiffPct.toFixed(2)}%
                      </span>
                    ) : (
                      '—'
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

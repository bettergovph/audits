import { useEffect, useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  ArrowLeft,
  ArrowRight,
  Building2,
  CheckCircle2,
  Download,
  Landmark,
  Search,
  ShieldAlert,
} from 'lucide-react';
import type {
  NgaDepartmentDossier,
  NgaDepartmentIndexData,
  NgaFsLine,
} from '../types';
import {
  downloadCsv,
  fmtInt,
  fmtPct,
  fmtPhpCompact,
  fmtPhpStatement,
  opinionBadgeClass,
} from '../utils/format';

interface Props {
  slug: string;
  initialYear?: number;
  loadNgaDepartments: () => Promise<NgaDepartmentIndexData | null>;
  loadNgaDepartmentDossier: (slug: string) => Promise<NgaDepartmentDossier | null>;
  onBack: () => void;
  onSelectDepartment: (slug: string, year?: number) => void;
  onOpenYear: (year: number) => void;
}

type DossierTab = 'statements' | 'agencies' | 'opinions' | 'findings' | 'recs';
type ChartMode = 'balance' | 'budget' | 'performance';

const SCOPE_LABELS: Record<string, string> = {
  ncr_cluster: 'NCR Clusters',
  ncr_nga: 'NCR Agencies',
  common_financial: 'Common Financial',
  regional_suc: 'Regional SUCs',
  regional_saa: 'Regional SAAs',
};

function renderBullets(text: string | null): string[] {
  if (!text) return [];
  return text
    .split(/\n+/)
    .map((s) => s.replace(/^[-•x]\s+/i, '').trim())
    .filter(Boolean);
}

function DeptStatementTable({
  year,
  deptName,
  title,
  subtitle,
  lines,
  compact,
}: {
  year: number;
  deptName: string;
  title: string;
  subtitle: string;
  lines: NgaFsLine[];
  compact: boolean;
}) {
  return (
    <div className="fs-statement">
      <div className="fs-statement-head">
        <div className="fs-statement-gov">{deptName}</div>
        <div className="fs-statement-title">{title}</div>
        <div className="fs-statement-sub">{subtitle}</div>
      </div>
      <table className="fs-table">
        <thead>
          <tr>
            <th>Account / Line Item</th>
            <th className="num">CY {year}</th>
          </tr>
        </thead>
        <tbody>
          {lines.length === 0 ? (
            <tr>
              <td colSpan={2} style={{ textAlign: 'center', color: 'var(--ed-ink-3)' }}>
                No statement lines recorded for CY {year}
              </td>
            </tr>
          ) : (
            lines.map((ln, idx) => {
              const isGrand =
                ln.lineItem.startsWith('TOTAL ') ||
                ln.lineItem.startsWith('NET ASSETS') ||
                ln.lineItem.startsWith('Surplus (Deficit) for the Period') ||
                ln.lineItem.startsWith('Cash and Cash Equivalents, Ending') ||
                ln.lineItem.startsWith('EXCESS OF INCOME');
              const cls = isGrand ? 'fs-total' : ln.isTotal ? 'fs-subtotal' : '';
              return (
                <tr key={`${ln.lineItem}-${idx}`} className={cls}>
                  <td>{ln.lineItem}</td>
                  <td className="num">{fmtPhpStatement(ln.amount, compact)}</td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}

export function NgaDepartmentPage({
  slug,
  initialYear,
  loadNgaDepartments,
  loadNgaDepartmentDossier,
  onBack,
  onSelectDepartment,
  onOpenYear,
}: Props) {
  const [dossier, setDossier] = useState<NgaDepartmentDossier | null>(null);
  const [deptIndex, setDeptIndex] = useState<NgaDepartmentIndexData | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedFy, setSelectedFy] = useState<number>(initialYear ?? 2025);
  const [activeTab, setActiveTab] = useState<DossierTab>('statements');
  const [chartMode, setChartMode] = useState<ChartMode>('balance');
  const [stmtCompact, setStmtCompact] = useState(true);
  const [agQuery, setAgQuery] = useState('');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setLoadError(null);
    setAgQuery('');
    Promise.all([loadNgaDepartmentDossier(slug), loadNgaDepartments()])
      .then(([res, idx]) => {
        if (cancelled) return;
        setDeptIndex(idx);
        if (!res) {
          setLoadError(`No dossier found for department "${slug}".`);
          setDossier(null);
          setLoading(false);
          return;
        }
        setDossier(res);
        const yrs = res.meta.availableYears;
        if (initialYear && yrs.includes(initialYear)) {
          setSelectedFy(initialYear);
        } else {
          setSelectedFy(res.meta.latestYear);
        }
        setActiveTab('statements');
        setLoading(false);
      })
      .catch((err) => {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : 'Unable to load department dossier');
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [slug, initialYear, loadNgaDepartmentDossier, loadNgaDepartments]);

  const handleSelectFy = (yr: number) => {
    setSelectedFy(yr);
    if (typeof window !== 'undefined') {
      const target = `/nga/departments/${slug}?fy=${yr}`;
      if (`${window.location.pathname}${window.location.search}` !== target) {
        window.history.replaceState(null, '', target);
      }
    }
  };

  const activeYearRow = useMemo(() => {
    if (!dossier) return null;
    return dossier.history.find((h) => h.year === selectedFy) ?? dossier.history[dossier.history.length - 1] ?? null;
  }, [dossier, selectedFy]);

  const chartSeries = useMemo(() => {
    if (!dossier) return [];
    return dossier.history.map((h) => ({
      year: String(h.year),
      Assets: h.assets != null ? Number((h.assets / 1e9).toFixed(2)) : null,
      Liabilities: h.liabilities != null ? Number((h.liabilities / 1e9).toFixed(2)) : null,
      Allotments: h.allotments != null ? Number((h.allotments / 1e9).toFixed(2)) : null,
      Obligations: h.obligations != null ? Number((h.obligations / 1e9).toFixed(2)) : null,
      Disbursements: h.disbursements != null ? Number((h.disbursements / 1e9).toFixed(2)) : null,
      Revenue: h.revenue != null ? Number((h.revenue / 1e9).toFixed(2)) : null,
      Expenses: h.expenses != null ? Number((h.expenses / 1e9).toFixed(2)) : null,
    }));
  }, [dossier]);

  const oversightSeries = useMemo(() => {
    if (!dossier) return [];
    return dossier.history
      .filter(
        (h) =>
          h.opinions.Unmodified + h.opinions.Qualified + h.opinions.Adverse + h.opinions.Disclaimer > 0 ||
          h.findingsCount > 0
      )
      .map((h) => ({
        year: String(h.year),
        Unmodified: h.opinions.Unmodified,
        Qualified: h.opinions.Qualified,
        Adverse: h.opinions.Adverse,
        Disclaimer: h.opinions.Disclaimer,
        Findings: h.findingsCount,
      }));
  }, [dossier]);

  const yrKey = String(selectedFy);
  const yrStatements = dossier?.statementsByYear[yrKey] ?? { sfp: [], sfperf: [], scf: [] };
  const yrAgencies = dossier?.agenciesByYear[yrKey] ?? [];
  const yrOpinions = dossier?.opinionsByYear[yrKey] ?? [];
  const yrFindings = dossier?.findingsByYear[yrKey] ?? [];
  const yrRecs = dossier?.priorRecsByYear[yrKey] ?? [];

  const filteredAgencies = useMemo(() => {
    const ql = agQuery.trim().toLowerCase();
    if (!ql) return yrAgencies;
    return yrAgencies.filter((a) => `${a.name} ${a.acronym ?? ''} ${a.opinion ?? ''}`.toLowerCase().includes(ql));
  }, [yrAgencies, agQuery]);

  if (loading) {
    return (
      <div className="card">
        <div className="card-body">Loading department dossier…</div>
      </div>
    );
  }

  if (loadError || !dossier || !activeYearRow) {
    return (
      <div className="ed-scope-banner" style={{ borderLeftColor: 'var(--ed-red)' }}>
        <div>
          <strong>Unable to load department dossier:</strong> {loadError ?? 'Not found.'}
          <div style={{ marginTop: 10 }}>
            <button type="button" className="btn" onClick={onBack}>
              <ArrowLeft size={14} /> Back to By Department
            </button>
          </div>
        </div>
      </div>
    );
  }

  const { meta } = dossier;
  const op = activeYearRow.opinions;
  const opTotal = op.Unmodified + op.Qualified + op.Adverse + op.Disclaimer;
  const unmodPct = opTotal > 0 ? (op.Unmodified / opTotal) * 100 : null;

  return (
    <div>
      {/* Top Action Strip */}
      <div className="toolbar" style={{ marginTop: 18, background: 'var(--ed-paper)', border: '1px solid var(--ed-rule)' }}>
        <button type="button" className="btn" onClick={onBack}>
          <ArrowLeft size={14} /> All National Departments
        </button>

        {deptIndex && (
          <select
            className="filter-select"
            value={meta.slug}
            onChange={(e) => onSelectDepartment(e.target.value)}
            aria-label="Switch department"
            style={{ maxWidth: 380 }}
          >
            {deptIndex.departments.map((d) => (
              <option key={d.slug} value={d.slug}>
                {d.code} — {d.name} ({d.firstYear}–{d.latestYear})
              </option>
            ))}
          </select>
        )}

        <button
          type="button"
          className="btn"
          style={{ marginLeft: 'auto' }}
          onClick={() => onOpenYear(selectedFy)}
        >
          View CY {selectedFy} National Report <ArrowRight size={14} />
        </button>
      </div>

      {/* Editorial Department Masthead */}
      <section className="ed-masthead nga-masthead">
        <div className="ed-masthead-inner">
          <div className="ed-masthead-meta">
            <span>National Government Department Dossier · {meta.code} · {meta.category}</span>
            <span>
              {meta.yearsCount} Fiscal Years ({meta.firstYear}–{meta.latestYear}) · {activeYearRow.accountingStandard} (CY {selectedFy})
            </span>
          </div>
          <h1 className="ed-masthead-title">{meta.name}</h1>
          <p className="ed-masthead-lede">
            Longitudinal balance sheets, income &amp; expenses, cash flows, SAAODB budget execution, attached agency
            schedules, and COA audit oversight for <strong>{meta.name}</strong> ({meta.code}).
          </p>
        </div>
      </section>

      {/* Year Selector Strip */}
      <div className="ed-year-subbar" style={{ marginTop: 22 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, flexWrap: 'wrap', gap: 10 }}>
          <div className="eyebrow">Selected Fiscal Year: CY {selectedFy}</div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <span className="badge badge-nga">{activeYearRow.accountingStandard}</span>
            {!meta.isActive && <span className="badge badge-other">Historical Entity</span>}
            <span style={{ fontSize: 12, color: 'var(--ed-ink-2)' }}>
              {fmtInt(activeYearRow.agencyCount)} Attached Agencies · {fmtInt(opTotal)} Opinions · {fmtInt(activeYearRow.findingsCount)} Findings
            </span>
          </div>
        </div>
        <div className="ed-year-subbar-buttons">
          {meta.availableYears.map((y) => (
            <button
              key={y}
              type="button"
              className={`ed-subyear-btn ${y === selectedFy ? 'active' : ''}`}
              onClick={() => handleSelectFy(y)}
            >
              {y}
            </button>
          ))}
        </div>
      </div>

      {/* Executive KPI Grid */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-header">
            <span>Total Assets (CY {selectedFy})</span>
            <Landmark size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(activeYearRow.assets)}</div>
          <div className="kpi-sub">
            <span>Liabilities: {fmtPhpCompact(activeYearRow.liabilities)}</span>
            <span>
              {meta.assetsCagr != null ? `CAGR: ${meta.assetsCagr > 0 ? '+' : ''}${meta.assetsCagr.toFixed(1)}%` : `Net: ${fmtPhpCompact(activeYearRow.netAssets)}`}
            </span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Budget Allotments (CY {selectedFy})</span>
            <Building2 size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(activeYearRow.allotments)}</div>
          <div className="kpi-sub">
            <span>Obligated: {fmtPct(activeYearRow.obligationRatePct)}</span>
            <span>Disbursed: {fmtPhpCompact(activeYearRow.disbursements)}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Revenue &amp; Expenses (CY {selectedFy})</span>
            <Landmark size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(activeYearRow.expenses)}</div>
          <div className="kpi-sub">
            <span>Revenue: {fmtPhpCompact(activeYearRow.revenue)}</span>
            <span>Surplus: {fmtPhpCompact(activeYearRow.surplusDeficit)}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>COA Audit Oversight (CY {selectedFy})</span>
            <CheckCircle2 size={15} color="#006939" />
          </div>
          <div className="kpi-value">{opTotal > 0 ? fmtInt(opTotal) : fmtInt(activeYearRow.agencyCount)}</div>
          <div className="kpi-sub">
            <span className="delta-up">
              {opTotal > 0 && unmodPct != null
                ? `${op.Unmodified} Unmodified (${fmtPct(unmodPct)})`
                : `${fmtInt(activeYearRow.agencyCount)} agencies tracked`}
            </span>
            <span>
              {fmtInt(activeYearRow.findingsCount)} findings · Disallow: {fmtPhpCompact(activeYearRow.disallowances)}
            </span>
          </div>
        </div>
      </div>

      {/* Longitudinal Charts */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">{meta.code} Financial Trajectory ({meta.firstYear}–{meta.latestYear}, ₱B)</h2>
              <p className="card-subtitle">Multi-decade trend across Balance Sheet, SAAODB execution, and Operating Expenses.</p>
            </div>
            <div className="pill-group">
              <button
                type="button"
                className={`pill-btn ${chartMode === 'balance' ? 'active' : ''}`}
                onClick={() => setChartMode('balance')}
              >
                Assets &amp; Liab
              </button>
              <button
                type="button"
                className={`pill-btn ${chartMode === 'budget' ? 'active' : ''}`}
                onClick={() => setChartMode('budget')}
              >
                Budget
              </button>
              <button
                type="button"
                className={`pill-btn ${chartMode === 'performance' ? 'active' : ''}`}
                onClick={() => setChartMode('performance')}
              >
                Rev &amp; Exp
              </button>
            </div>
          </div>
          <div className="card-body" style={{ height: 320 }}>
            <ResponsiveContainer width="100%" height="100%">
              {chartMode === 'budget' ? (
                <BarChart data={chartSeries.filter((d) => d.Allotments != null)} margin={{ top: 10, right: 14, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf5" />
                  <XAxis dataKey="year" style={{ fontSize: 11 }} />
                  <YAxis tickFormatter={(v) => `₱${v}B`} style={{ fontSize: 11 }} />
                  <Tooltip formatter={(v) => [`₱${fmtInt(Number(v))}B`, undefined]} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Allotments" fill="#0b4fd9" />
                  <Bar dataKey="Obligations" fill="#4a6b5a" />
                  <Bar dataKey="Disbursements" fill="#b8893a" />
                </BarChart>
              ) : (
                <AreaChart data={chartSeries} margin={{ top: 10, right: 14, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf5" />
                  <XAxis dataKey="year" style={{ fontSize: 11 }} />
                  <YAxis tickFormatter={(v) => `₱${v}B`} style={{ fontSize: 11 }} />
                  <Tooltip formatter={(v) => [v != null ? `₱${fmtInt(Number(v))}B` : 'n/a', undefined]} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  {chartMode === 'balance' ? (
                    <>
                      <Area type="monotone" dataKey="Assets" stroke="#0b4fd9" fill="#0b4fd9" fillOpacity={0.14} strokeWidth={2} connectNulls />
                      <Area type="monotone" dataKey="Liabilities" stroke="#c8102e" fill="#c8102e" fillOpacity={0.08} strokeWidth={2} connectNulls />
                    </>
                  ) : (
                    <>
                      <Area type="monotone" dataKey="Revenue" stroke="#006939" fill="#006939" fillOpacity={0.14} strokeWidth={2} connectNulls />
                      <Area type="monotone" dataKey="Expenses" stroke="#c8102e" fill="#c8102e" fillOpacity={0.08} strokeWidth={2} connectNulls />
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
              <h2 className="card-title">Audit Opinions &amp; Findings History</h2>
              <p className="card-subtitle">Annual audit opinion outcomes and flagged observations across attached agencies.</p>
            </div>
          </div>
          <div className="card-body" style={{ height: 320 }}>
            {oversightSeries.length === 0 ? (
              <div style={{ height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'var(--ed-ink-3)' }}>
                No agency-level audit opinion or finding tables recorded for this department.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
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
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {/* Department Year Explorer (Full Dedicated Panels — No Accordion) */}
      <div className="card">
        <div className="card-header">
          <div className="pill-group" role="tablist">
            <button
              type="button"
              className={`pill-btn ${activeTab === 'statements' ? 'active' : ''}`}
              onClick={() => setActiveTab('statements')}
            >
              Financial Statements (CY {selectedFy})
            </button>
            <button
              type="button"
              className={`pill-btn ${activeTab === 'agencies' ? 'active' : ''}`}
              onClick={() => setActiveTab('agencies')}
            >
              Attached Agencies ({yrAgencies.length})
            </button>
            <button
              type="button"
              className={`pill-btn ${activeTab === 'opinions' ? 'active' : ''}`}
              onClick={() => setActiveTab('opinions')}
            >
              Audit Opinions ({yrOpinions.length})
            </button>
            <button
              type="button"
              className={`pill-btn ${activeTab === 'findings' ? 'active' : ''}`}
              onClick={() => setActiveTab('findings')}
            >
              Findings ({yrFindings.length})
            </button>
            <button
              type="button"
              className={`pill-btn ${activeTab === 'recs' ? 'active' : ''}`}
              onClick={() => setActiveTab('recs')}
            >
              Prior-Year Recs ({yrRecs.length})
            </button>
          </div>

          {activeTab === 'statements' && (
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <div className="pill-group">
                <button
                  type="button"
                  className={`pill-btn ${stmtCompact ? 'active' : ''}`}
                  onClick={() => setStmtCompact(true)}
                >
                  Compact (₱B/M)
                </button>
                <button
                  type="button"
                  className={`pill-btn ${!stmtCompact ? 'active' : ''}`}
                  onClick={() => setStmtCompact(false)}
                >
                  Exact (₱)
                </button>
              </div>
              <button
                type="button"
                className="btn"
                onClick={() => {
                  const rows = [
                    ...yrStatements.sfp.map((l) => ['Financial Position', l.section, l.lineItem, l.amount, l.page]),
                    ...yrStatements.sfperf.map((l) => ['Financial Performance', l.section, l.lineItem, l.amount, l.page]),
                    ...yrStatements.scf.map((l) => ['Cash Flows', l.section, l.lineItem, l.amount, l.page]),
                  ];
                  downloadCsv(
                    `coa-nga-${selectedFy}-${meta.slug}-fs.csv`,
                    ['Statement', 'Section', 'Line Item', 'Amount (PHP)', 'Source Page'],
                    rows
                  );
                }}
              >
                <Download size={14} /> Export FS CSV
              </button>
            </div>
          )}
        </div>

        {/* TAB 1: FULL RECONSTRUCTED FINANCIAL STATEMENTS */}
        {activeTab === 'statements' && (
          <div className="card-body">
            <div className="fs-grid" style={{ marginBottom: 0 }}>
              <DeptStatementTable
                year={selectedFy}
                deptName={meta.name}
                title="Statement of Financial Position"
                subtitle={`As at December 31, ${selectedFy}`}
                lines={yrStatements.sfp}
                compact={stmtCompact}
              />
              <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
                <DeptStatementTable
                  year={selectedFy}
                  deptName={meta.name}
                  title="Statement of Financial Performance"
                  subtitle={`For the Year Ended December 31, ${selectedFy}`}
                  lines={yrStatements.sfperf}
                  compact={stmtCompact}
                />
                <DeptStatementTable
                  year={selectedFy}
                  deptName={meta.name}
                  title="Statement of Cash Flows"
                  subtitle={`For the Year Ended December 31, ${selectedFy}`}
                  lines={yrStatements.scf}
                  compact={stmtCompact}
                />
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: ATTACHED AGENCIES */}
        {activeTab === 'agencies' && (
          <div>
            <div className="toolbar">
              <div className="search-box">
                <Search size={15} className="search-icon" />
                <input
                  type="text"
                  placeholder="Filter attached agencies by name, acronym, or opinion…"
                  value={agQuery}
                  onChange={(e) => setAgQuery(e.target.value)}
                />
              </div>
              <button
                type="button"
                className="btn"
                onClick={() =>
                  downloadCsv(
                    `coa-nga-${selectedFy}-${meta.slug}-agencies.csv`,
                    ['Agency', 'Acronym', 'Allotments (PHP)', 'Obligations (PHP)', 'Disbursements (PHP)', 'PPE (PHP)', 'Disallowances (PHP)', 'Opinion'],
                    filteredAgencies.map((a) => [a.name, a.acronym, a.allotments, a.obligations, a.disbursements, a.ppe, a.disallowances, a.opinion])
                  )
                }
              >
                <Download size={14} /> Export Agencies
              </button>
            </div>
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Agency / Operating Unit</th>
                    <th className="num">Allotments</th>
                    <th className="num">Obligations</th>
                    <th className="num">Disbursed %</th>
                    <th className="num">PPE</th>
                    <th className="num">Disallowances</th>
                    <th>Audit Opinion</th>
                    <th className="num">Findings</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredAgencies.length === 0 ? (
                    <tr>
                      <td colSpan={8} style={{ textAlign: 'center', color: 'var(--ed-ink-3)', padding: 28 }}>
                        No agency-level records recorded for {meta.code} in CY {selectedFy}.
                      </td>
                    </tr>
                  ) : (
                    filteredAgencies.map((a) => (
                      <tr key={a.id}>
                        <td>
                          <div className="cell-primary">
                            {a.name}
                            {a.acronym && <span className="badge badge-other" style={{ marginLeft: 8 }}>{a.acronym}</span>}
                          </div>
                        </td>
                        <td className="num">{fmtPhpCompact(a.allotments)}</td>
                        <td className="num">{fmtPhpCompact(a.obligations)}</td>
                        <td className="num">{fmtPct(a.disbursementRatePct)}</td>
                        <td className="num">{fmtPhpCompact(a.ppe)}</td>
                        <td className="num">{fmtPhpCompact(a.disallowances)}</td>
                        <td>
                          {a.opinion ? <span className={`badge ${opinionBadgeClass(a.opinion)}`}>{a.opinion}</span> : '—'}
                        </td>
                        <td className="num">{a.findingsCount > 0 ? fmtInt(a.findingsCount) : '—'}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* TAB 3: AUDIT OPINIONS */}
        {activeTab === 'opinions' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Agency / Unit</th>
                  <th>Scope &amp; Cluster/Region</th>
                  <th>Opinion</th>
                  <th>Reasons for Modified Opinion</th>
                  <th className="num">Page</th>
                </tr>
              </thead>
              <tbody>
                {yrOpinions.length === 0 ? (
                  <tr>
                    <td colSpan={5} style={{ textAlign: 'center', color: 'var(--ed-ink-3)', padding: 28 }}>
                      No Part VI audit opinion table rows linked to {meta.code} in CY {selectedFy}.
                    </td>
                  </tr>
                ) : (
                  yrOpinions.map((o) => {
                    const bullets = renderBullets(o.reasonsText);
                    return (
                      <tr key={o.id}>
                        <td>
                          <div className="cell-primary">{o.agencyName}</div>
                          {o.acronym && <div className="cell-secondary">{o.acronym}</div>}
                        </td>
                        <td style={{ fontSize: 12.5 }}>
                          <div>{SCOPE_LABELS[o.scope] ?? o.scope}</div>
                          <div className="cell-secondary">{o.clusterOrRegion}</div>
                        </td>
                        <td>
                          <span className={`badge ${opinionBadgeClass(o.opinion)}`}>{o.opinion}</span>
                        </td>
                        <td style={{ maxWidth: 480, fontSize: 12.5, color: 'var(--ed-ink-2)' }}>
                          {bullets.length > 0 ? (
                            <ul style={{ margin: 0, paddingLeft: 16 }}>
                              {bullets.map((b, i) => (
                                <li key={i}>{b}</li>
                              ))}
                            </ul>
                          ) : (
                            '—'
                          )}
                        </td>
                        <td className="num mono">p.{o.sourcePage}</td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        )}

        {/* TAB 4: FINDINGS */}
        {activeTab === 'findings' && (
          <div className="card-body">
            {yrFindings.length === 0 ? (
              <div style={{ textAlign: 'center', color: 'var(--ed-ink-3)', padding: 24 }}>
                No Part VII audit observations linked to {meta.code} in CY {selectedFy}.
              </div>
            ) : (
              <div className="finding-list">
                {yrFindings.map((f) => (
                  <div key={f.id} className="finding-card">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, flexWrap: 'wrap', marginBottom: 6 }}>
                      <div>
                        <span className="badge badge-other" style={{ marginRight: 8 }}>
                          {SCOPE_LABELS[f.scope] ?? f.scope}
                        </span>
                        <strong>{f.agencyName ?? meta.name}</strong>
                        <span className="cell-secondary" style={{ marginLeft: 8 }}>
                          {f.categoryNo ? `#${f.categoryNo} ` : ''}
                          {f.categoryTitle}
                        </span>
                      </div>
                      <div style={{ display: 'flex', gap: 10, alignItems: 'center' }}>
                        {f.amount != null && (
                          <span className="badge badge-adverse" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                            <ShieldAlert size={12} /> {fmtPhpCompact(f.amount)}
                          </span>
                        )}
                        <span className="mono" style={{ fontSize: 11, color: 'var(--ed-ink-3)' }}>
                          p.{f.sourcePage}
                        </span>
                      </div>
                    </div>
                    {f.projectOrFund && (
                      <div style={{ fontSize: 12, color: 'var(--ed-navy)', marginBottom: 4 }}>
                        Project / Fund: {f.projectOrFund}
                      </div>
                    )}
                    <p style={{ margin: '4px 0', fontSize: 13.5, lineHeight: 1.55 }}>{f.observation}</p>
                    {f.recommendation && (
                      <p style={{ margin: '6px 0 0', fontSize: 12.5, color: 'var(--ed-ink-2)' }}>
                        <strong>Recommendation:</strong> {f.recommendation}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* TAB 5: PRIOR-YEAR RECOMMENDATIONS */}
        {activeTab === 'recs' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Agency / Unit</th>
                  <th>Scope &amp; Cluster/Region</th>
                  <th className="num">Total</th>
                  <th className="num">Implemented</th>
                  <th className="num">Not Impl.</th>
                  <th style={{ minWidth: 130 }}>Impl. Rate</th>
                  <th>Remarks</th>
                </tr>
              </thead>
              <tbody>
                {yrRecs.length === 0 ? (
                  <tr>
                    <td colSpan={7} style={{ textAlign: 'center', color: 'var(--ed-ink-3)', padding: 28 }}>
                      No Part VIII prior-year recommendation scorecards linked to {meta.code} in CY {selectedFy}.
                    </td>
                  </tr>
                ) : (
                  yrRecs.map((pr) => (
                    <tr key={pr.id}>
                      <td>
                        <div className="cell-primary">{pr.agencyName}</div>
                      </td>
                      <td style={{ fontSize: 12.5 }}>
                        <div>{SCOPE_LABELS[pr.scope] ?? pr.scope}</div>
                        <div className="cell-secondary">{pr.clusterOrRegion}</div>
                      </td>
                      <td className="num">{fmtInt(pr.total)}</td>
                      <td className="num">{fmtInt(pr.implemented)}</td>
                      <td className="num">{fmtInt(pr.notImplemented)}</td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <div className="nga-progress-track">
                            <div
                              className="nga-progress-fill"
                              style={{
                                width: `${Math.min(100, Math.max(0, pr.implRatePct ?? 0))}%`,
                                background: (pr.implRatePct ?? 0) >= 60 ? '#006939' : '#b8893a',
                              }}
                            />
                          </div>
                          <span className="mono" style={{ fontSize: 11.5 }}>{fmtPct(pr.implRatePct)}</span>
                        </div>
                      </td>
                      <td style={{ maxWidth: 300, fontSize: 12, color: 'var(--ed-ink-2)' }}>{pr.remarks ?? '—'}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

import { Fragment, useEffect, useMemo, useState } from 'react';
import {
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
  AlertTriangle,
  ArrowDownUp,
  ArrowRight,
  Building2,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Download,
  FileText,
  Landmark,
  Search,
  ShieldAlert,
} from 'lucide-react';
import type {
  NgaAgencyRow,
  NgaYearBundle,
} from '../types';
import {
  downloadCsv,
  fmtInt,
  fmtPct,
  fmtPhpCompact,
  opinionBadgeClass,
} from '../utils/format';

interface Props {
  year: number;
  loadNgaYear: (year: number) => Promise<NgaYearBundle | null>;
  onSelectYear: (year: number) => void;
  onOpenDepartment: (slug: string, year?: number) => void;
  onSwitchToLgu: () => void;
}

type ExplorerTab =
  | 'departments'
  | 'agencies'
  | 'findings'
  | 'opinions'
  | 'recs'
  | 'compliance';

type DeptChartMode = 'budget' | 'balance' | 'performance';
type RightChartMode = 'findings' | 'opinions';
type ComplianceSubTab = 'disallowances' | 'overdrafts' | 'commitmentFees';

const SCOPE_LABELS: Record<string, string> = {
  ncr_cluster: 'NCR Clusters',
  ncr_nga: 'NCR Agencies',
  common_financial: 'Common Financial (All)',
  regional_suc: 'Regional SUCs',
  regional_saa: 'Regional SAAs',
};

function fmtScopeLabel(scope: string): string {
  return SCOPE_LABELS[scope] ?? scope;
}

function renderBullets(text: string | null): string[] {
  if (!text) return [];
  return text
    .split(/\n+/)
    .map((s) => s.replace(/^[-•x]\s+/i, '').trim())
    .filter(Boolean);
}

export function NgaYearPage({
  year,
  loadNgaYear,
  onSelectYear,
  onOpenDepartment,
  onSwitchToLgu,
}: Props) {
  const [bundle, setBundle] = useState<NgaYearBundle | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [deptChartMode, setDeptChartMode] = useState<DeptChartMode>('budget');
  const [rightChartMode, setRightChartMode] = useState<RightChartMode>('findings');

  const [activeTab, setActiveTab] = useState<ExplorerTab>('departments');
  const [q, setQ] = useState('');
  const [page, setPage] = useState(0);
  const pageSize = 30;

  // Departments state
  const [deptSort, setDeptSort] = useState<'assets' | 'allotments' | 'disbursements' | 'expenses' | 'disallowances'>('assets');

  // Agencies state
  const [agDeptFilter, setAgDeptFilter] = useState<string>('all');
  const [agOpinionFilter, setAgOpinionFilter] = useState<string>('all');
  const [agSort, setAgSort] = useState<'allotments' | 'disbursementRatePct' | 'disallowances' | 'ppe' | 'expenses' | 'findingsAmount' | 'priorRecsImplRatePct'>('allotments');
  const [expandedAgencyId, setExpandedAgencyId] = useState<number | null>(null);

  // Findings state
  const [findScope, setFindScope] = useState<string>('all');
  const [findCategory, setFindCategory] = useState<string>('all');
  const [findSort, setFindSort] = useState<'amount' | 'page'>('amount');
  const [expandedFindingIds, setExpandedFindingIds] = useState<Record<number, boolean>>({});

  // Opinions state
  const [opScope, setOpScope] = useState<string>('all');
  const [opFilter, setOpFilter] = useState<string>('all');

  // Prior-year recs state
  const [recScope, setRecScope] = useState<string>('all');
  const [recSort, setRecSort] = useState<'implAsc' | 'implDesc' | 'totalDesc' | 'notImplDesc'>('notImplDesc');

  // Compliance sub-tab
  const [compTab, setCompTab] = useState<ComplianceSubTab>('disallowances');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setLoadError(null);
    loadNgaYear(year)
      .then((res) => {
        if (cancelled) return;
        if (!res) {
          setLoadError(`CY ${year} National Government data bundle is not available yet.`);
        } else {
          setDeptChartMode(res.kpis.allotments > 0 ? 'budget' : 'balance');
          setRightChartMode(res.findingsCategories.some((c) => c.scope === 'ncr_nga' && c.totalAmount > 0) ? 'findings' : 'opinions');
          setPage(0);
          setExpandedAgencyId(null);
        }
        setBundle(res);
        setLoading(false);
      })
      .catch((err) => {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : 'Unable to load NGA report data');
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [year, loadNgaYear]);

  const switchTab = (tab: ExplorerTab) => {
    setActiveTab(tab);
    setPage(0);
    setQ('');
  };

  // Charts data
  const deptChartData = useMemo(() => {
    if (!bundle) return [];
    const sorted = [...bundle.departments]
      .sort((a, b) => {
        if (deptChartMode === 'budget') return (b.allotments ?? 0) - (a.allotments ?? 0);
        if (deptChartMode === 'balance') return (b.assets ?? 0) - (a.assets ?? 0);
        return (b.expenses ?? 0) - (a.expenses ?? 0);
      })
      .slice(0, 12);

    return sorted.map((d) => ({
      code: d.code,
      name: d.name,
      Allotments: Number(((d.allotments ?? 0) / 1e9).toFixed(1)),
      Obligations: Number(((d.obligations ?? 0) / 1e9).toFixed(1)),
      Disbursements: Number(((d.disbursements ?? 0) / 1e9).toFixed(1)),
      Assets: Number(((d.assets ?? 0) / 1e9).toFixed(1)),
      PPE: Number(((d.ppe ?? 0) / 1e9).toFixed(1)),
      Revenue: Number(((d.revenue ?? 0) / 1e9).toFixed(1)),
      Expenses: Number(((d.expenses ?? 0) / 1e9).toFixed(1)),
    }));
  }, [bundle, deptChartMode]);

  const findingsChartData = useMemo(() => {
    if (!bundle) return [];
    return bundle.findingsCategories
      .filter((c) => c.scope === 'ncr_nga' && c.totalAmount > 0)
      .slice(0, 10)
      .map((c) => {
        const shortTitle =
          c.categoryTitle.length > 42
            ? `${c.categoryNo ? `#${c.categoryNo} ` : ''}${c.categoryTitle.slice(0, 38)}…`
            : `${c.categoryNo ? `#${c.categoryNo} ` : ''}${c.categoryTitle}`;
        return {
          label: shortTitle,
          fullTitle: c.categoryTitle,
          AmountB: Number((c.totalAmount / 1e9).toFixed(2)),
          count: c.count,
        };
      });
  }, [bundle]);

  const opinionsChartData = useMemo(() => {
    if (!bundle) return [];
    return (['ncr_cluster', 'regional_suc', 'regional_saa'] as const).map((sc) => {
      const row = bundle.kpis.opinionsByScope[sc] ?? {};
      return {
        scope: fmtScopeLabel(sc),
        Unmodified: row.Unmodified ?? 0,
        Qualified: row.Qualified ?? 0,
        Adverse: row.Adverse ?? 0,
        Disclaimer: row.Disclaimer ?? 0,
      };
    });
  }, [bundle]);

  // Filtered + sorted lists per tab
  const filteredDepts = useMemo(() => {
    if (!bundle) return [];
    const ql = q.trim().toLowerCase();
    return bundle.departments
      .filter((d) => !ql || `${d.name} ${d.code}`.toLowerCase().includes(ql))
      .sort((a, b) => (b[deptSort] ?? -Infinity) - (a[deptSort] ?? -Infinity));
  }, [bundle, q, deptSort]);

  const filteredAgencies = useMemo(() => {
    if (!bundle) return [];
    const ql = q.trim().toLowerCase();
    return bundle.agencies
      .filter((a) => {
        if (agDeptFilter !== 'all' && String(a.deptId) !== agDeptFilter) return false;
        if (agOpinionFilter !== 'all' && (a.opinion ?? 'None') !== agOpinionFilter) return false;
        if (ql) {
          const hay = `${a.name} ${a.acronym ?? ''} ${a.deptName} ${a.deptCode}`.toLowerCase();
          if (!hay.includes(ql)) return false;
        }
        return true;
      })
      .sort((a, b) => (b[agSort] ?? -Infinity) - (a[agSort] ?? -Infinity));
  }, [bundle, q, agDeptFilter, agOpinionFilter, agSort]);

  const filteredFindings = useMemo(() => {
    if (!bundle) return [];
    const ql = q.trim().toLowerCase();
    return bundle.findings
      .filter((f) => {
        if (findScope !== 'all' && f.scope !== findScope) return false;
        if (findCategory !== 'all' && `${f.scope}::${f.categoryNo ?? ''}::${f.categoryTitle}` !== findCategory) {
          return false;
        }
        if (ql) {
          const hay = `${f.agencyName ?? ''} ${f.projectOrFund ?? ''} ${f.observation} ${f.categoryTitle}`.toLowerCase();
          if (!hay.includes(ql)) return false;
        }
        return true;
      })
      .sort((a, b) =>
        findSort === 'amount'
          ? (b.amount ?? -1) - (a.amount ?? -1)
          : a.sourcePage - b.sourcePage
      );
  }, [bundle, q, findScope, findCategory, findSort]);

  const filteredOpinions = useMemo(() => {
    if (!bundle) return [];
    const ql = q.trim().toLowerCase();
    return bundle.opinions.filter((o) => {
      if (opScope !== 'all' && o.scope !== opScope) return false;
      if (opFilter !== 'all' && o.opinion !== opFilter) return false;
      if (ql) {
        const hay = `${o.agencyName} ${o.acronym ?? ''} ${o.clusterOrRegion} ${o.reasonsText ?? ''}`.toLowerCase();
        if (!hay.includes(ql)) return false;
      }
      return true;
    });
  }, [bundle, q, opScope, opFilter]);

  const filteredRecs = useMemo(() => {
    if (!bundle) return [];
    const ql = q.trim().toLowerCase();
    return bundle.priorYearRecs
      .filter((r) => {
        if (recScope !== 'all' && r.scope !== recScope) return false;
        if (ql) {
          const hay = `${r.agencyName} ${r.clusterOrRegion} ${r.remarks ?? ''}`.toLowerCase();
          if (!hay.includes(ql)) return false;
        }
        return true;
      })
      .sort((a, b) => {
        if (recSort === 'implAsc') return (a.implRatePct ?? 999) - (b.implRatePct ?? 999);
        if (recSort === 'implDesc') return (b.implRatePct ?? -1) - (a.implRatePct ?? -1);
        if (recSort === 'totalDesc') return b.total - a.total;
        return b.notImplemented - a.notImplemented;
      });
  }, [bundle, q, recScope, recSort]);

  const filteredCompliance = useMemo(() => {
    if (!bundle) return [];
    const ql = q.trim().toLowerCase();
    if (compTab === 'disallowances') {
      return bundle.compliance.disallowances.filter(
        (d) => !ql || `${d.agencyName} ${d.deptName} ${d.deptCode}`.toLowerCase().includes(ql)
      );
    }
    if (compTab === 'overdrafts') {
      return bundle.compliance.overdrafts.filter(
        (o) => !ql || `${o.agencyName} ${o.deptName} ${o.actCode ?? ''}`.toLowerCase().includes(ql)
      );
    }
    return bundle.compliance.commitmentFees.filter(
      (c) => !ql || `${c.availingAgency} ${c.creditor ?? ''} ${c.project ?? ''} ${c.loanAccount ?? ''}`.toLowerCase().includes(ql)
    );
  }, [bundle, q, compTab]);

  // Agency findings lookup map for expandable agency dossier
  const findingsByAgencyId = useMemo(() => {
    const map = new Map<number, typeof filteredFindings>();
    if (!bundle) return map;
    for (const f of bundle.findings) {
      if (f.agencyId != null) {
        const arr = map.get(f.agencyId);
        if (arr) arr.push(f);
        else map.set(f.agencyId, [f]);
      }
    }
    return map;
  }, [bundle]);

  const activeListCount = useMemo(() => {
    switch (activeTab) {
      case 'departments':
        return filteredDepts.length;
      case 'agencies':
        return filteredAgencies.length;
      case 'findings':
        return filteredFindings.length;
      case 'opinions':
        return filteredOpinions.length;
      case 'recs':
        return filteredRecs.length;
      case 'compliance':
        return filteredCompliance.length;
    }
  }, [
    activeTab,
    filteredDepts.length,
    filteredAgencies.length,
    filteredFindings.length,
    filteredOpinions.length,
    filteredRecs.length,
    filteredCompliance.length,
  ]);

  const totalPages = Math.max(1, Math.ceil(activeListCount / pageSize));

  const handleExportActiveCsv = () => {
    if (!bundle) return;
    if (activeTab === 'departments') {
      downloadCsv(
        `coa-nga-${year}-departments.csv`,
        ['Code', 'Department', 'Agencies', 'Total Assets', 'Total Liabilities', 'Net Assets', 'Revenue', 'Operating Expenses', 'Surplus/Deficit', 'Allotments', 'Obligations', 'Disbursements', 'Disallowances'],
        filteredDepts.map((d) => [
          d.code, d.name, d.agencyCount, d.assets, d.liabilities, d.netAssets, d.revenue, d.expenses, d.surplusDeficit, d.allotments, d.obligations, d.disbursements, d.disallowances,
        ])
      );
    } else if (activeTab === 'agencies') {
      downloadCsv(
        `coa-nga-${year}-agencies.csv`,
        ['Department', 'Agency', 'Acronym', 'Allotments', 'Obligations', 'Disbursements', 'Disbursement %', 'Cash', 'PPE', 'Disallowances', 'Advances', 'Revenue', 'Expenses', 'Audit Opinion', 'Prior Recs Total', 'Prior Recs Impl %', 'Findings Count', 'Findings Amount'],
        filteredAgencies.map((a) => [
          a.deptName, a.name, a.acronym, a.allotments, a.obligations, a.disbursements, a.disbursementRatePct, a.cash, a.ppe, a.disallowances, a.advances, a.revenue, a.expenses, a.opinion, a.priorRecsTotal, a.priorRecsImplRatePct, a.findingsCount, a.findingsAmount,
        ])
      );
    } else if (activeTab === 'findings') {
      downloadCsv(
        `coa-nga-${year}-findings.csv`,
        ['Scope', 'Category No', 'Category', 'Agency', 'Project/Fund', 'Amount (PHP)', 'Observation', 'Source Page'],
        filteredFindings.map((f) => [
          f.scope, f.categoryNo, f.categoryTitle, f.agencyName, f.projectOrFund, f.amount, f.observation, f.sourcePage,
        ])
      );
    } else if (activeTab === 'opinions') {
      downloadCsv(
        `coa-nga-${year}-opinions.csv`,
        ['Scope', 'Cluster/Region', 'Agency', 'Acronym', 'Opinion', 'Reasons Count', 'Modified Opinion Reasons', 'Page'],
        filteredOpinions.map((o) => [
          o.scope, o.clusterOrRegion, o.agencyName, o.acronym, o.opinion, o.reasonsCount, o.reasonsText, o.sourcePage,
        ])
      );
    } else if (activeTab === 'recs') {
      downloadCsv(
        `coa-nga-${year}-prior-year-recs.csv`,
        ['Scope', 'Cluster/Region', 'Agency', 'Total', 'Implemented/Closed', 'Not Implemented', 'Reiterated', 'Restated', 'Not Reiterated', 'Impl Rate %', 'Remarks'],
        filteredRecs.map((r) => [
          r.scope, r.clusterOrRegion, r.agencyName, r.total, r.implemented, r.notImplemented, r.reiterated, r.restated, r.notReiterated, r.implRatePct, r.remarks,
        ])
      );
    } else if (compTab === 'disallowances') {
      downloadCsv(
        `coa-nga-${year}-disallowances.csv`,
        ['Dept', 'Agency', 'Disallowances/Charges (PHP)', 'Advances (PHP)', 'Opinion'],
        bundle.compliance.disallowances.map((d) => [d.deptName, d.agencyName, d.amount, d.advances, d.opinion])
      );
    } else if (compTab === 'overdrafts') {
      downloadCsv(
        `coa-nga-${year}-overdrafts.csv`,
        ['Department', 'Agency', 'Act', 'PS', 'MOOE', 'FinEx', 'CO', 'Total'],
        bundle.compliance.overdrafts.map((o) => [o.deptName, o.agencyName, o.actCode, o.ps, o.mooe, o.finex, o.co, o.total])
      );
    } else {
      downloadCsv(
        `coa-nga-${year}-commitment-fees.csv`,
        ['Section', 'Creditor', 'Availing Agency', 'Project', 'Loan Account', 'Amount (PHP)'],
        bundle.compliance.commitmentFees.map((c) => [c.section, c.creditor, c.availingAgency, c.project, c.loanAccount, c.amount])
      );
    }
  };

  if (loading) {
    return (
      <div className="card">
        <div className="card-body">Loading CY {year} National Government Agencies (NGA) report tables…</div>
      </div>
    );
  }

  if (loadError || !bundle) {
    return (
      <div className="ed-scope-banner" style={{ borderLeftColor: 'var(--ed-red)' }}>
        <div>
          <strong>Unable to load CY {year} NGA report:</strong> {loadError ?? 'Dataset unavailable.'}
          <div style={{ marginTop: 10 }}>
            <button type="button" className="btn" onClick={onSwitchToLgu}>
              Return to Local Government (LGU) Explorer
            </button>
          </div>
        </div>
      </div>
    );
  }

  const { kpis, meta } = bundle;
  const unmodPct = kpis.opinionsTotal > 0 ? (kpis.opinionsCounts.Unmodified / kpis.opinionsTotal) * 100 : 0;

  return (
    <div>
      {/* Editorial NGA Year Masthead */}
      <section className="ed-masthead nga-masthead">
        <div className="ed-masthead-inner">
          <div className="ed-masthead-meta">
            <span>Republic of the Philippines · Commission on Audit · audits.bettergov.ph</span>
            <span>
              CY {meta.year} National Government AFR ·{' '}
              {meta.sources.length >= 2
                ? `${meta.sources.map((s) => `${s.volume.toUpperCase()} (${s.pages} pp.)`).join(' & ')}`
                : `${meta.sources[0]?.pages ?? '—'} pp. (${meta.accountingStandard})`}
            </span>
          </div>
          <h1 className="ed-masthead-title">
            National Government Agencies — CY {meta.year} Audit &amp; Financial Report
          </h1>
          <p className="ed-masthead-lede">
            Consolidated {meta.accountingStandard} Financial Statements across {kpis.departmentCount} Executive, Legislative, Judicial &amp; Constitutional Departments
            {kpis.agencyCount > 0 ? `, plus ${fmtInt(kpis.agencyCount)} agency-level execution, schedule & audit records` : ''}.
          </p>
        </div>
      </section>

      {/* Year Switcher + Reconciliation Proof Strip */}
      <div className="ed-year-subbar" style={{ marginTop: 22 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, flexWrap: 'wrap', gap: 10 }}>
          <div className="eyebrow">National Government Calendar Year ({meta.year})</div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <span className="badge badge-nga">{meta.accountingStandard}</span>
            <span className="badge badge-other">CY 1997–2025 Archive ({meta.availableYears.length} Years)</span>
            <span style={{ fontSize: 12, color: 'var(--ed-ink-2)' }}>
              {kpis.departmentCount} Departments · {fmtInt(kpis.agencyCount)} Agencies · {fmtInt(kpis.opinionsTotal)} Audit Opinions
            </span>
          </div>
        </div>
        <div className="ed-year-subbar-buttons">
          {meta.availableYears.map((y) => (
            <button
              key={y}
              type="button"
              className={`ed-subyear-btn ${y === year ? 'active' : ''}`}
              onClick={() => onSelectYear(y)}
            >
              {y}
            </button>
          ))}
        </div>
        <div className="nga-recon-strip">
          {meta.reconciliation.deptFsAssetsDiffPct != null && (
            <span className="nga-recon-pill">
              <CheckCircle2 size={13} color="#006939" />
              Dept FS vs. Published Total: <strong>{meta.reconciliation.deptFsAssetsDiffPct.toFixed(2)}% diff</strong>
            </span>
          )}
          {meta.reconciliation.saaodbAllotmentsDiffPct != null && (
            <span className="nga-recon-pill">
              <CheckCircle2 size={13} color="#006939" />
              SAAODB Allotments/Oblig/Disb: <strong>{meta.reconciliation.saaodbAllotmentsDiffPct.toFixed(2)}% diff</strong>
            </span>
          )}
          {meta.reconciliation.schedulesMaxDiffPct != null && (
            <span className="nga-recon-pill">
              <CheckCircle2 size={13} color="#006939" />
              Agency Schedules: <strong>≤ {meta.reconciliation.schedulesMaxDiffPct.toFixed(4)}% diff</strong>
            </span>
          )}
          {meta.reconciliation.ncrPriorRecsMatched && (
            <span className="nga-recon-pill">
              <CheckCircle2 size={13} color="#006939" />
              NCR Prior-Year Recs: <strong>{meta.reconciliation.ncrPriorRecsMatched}</strong>
            </span>
          )}
          {meta.reconciliation.appropriationsSpfNote && (
            <span className="nga-recon-pill">
              <Landmark size={13} color="#0b4fd9" />
              {meta.reconciliation.appropriationsSpfNote}
            </span>
          )}
        </div>
      </div>

      {/* Executive KPI Grid - Row 1: Financials & Opinions */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-header">
            <span>Total Assets ({year})</span>
            <Landmark size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(kpis.assets)}</div>
          <div className="kpi-sub">
            <span>Liabilities: {fmtPhpCompact(kpis.liabilities)}</span>
            <span className="delta-down">Net: {fmtPhpCompact(kpis.netAssets)}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Budget Allotments ({year})</span>
            <Building2 size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(kpis.allotments)}</div>
          <div className="kpi-sub">
            <span>Obligated: {fmtPct(kpis.obligationRatePct)}</span>
            <span>Disbursed: {fmtPhpCompact(kpis.disbursements)}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Revenue &amp; Expenses</span>
            <ArrowDownUp size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(kpis.revenue)}</div>
          <div className="kpi-sub">
            <span>Expenses: {fmtPhpCompact(kpis.expenses)}</span>
            <span>Surplus/(Deficit): {fmtPhpCompact(kpis.surplusDeficit)}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Audit Opinions Issued</span>
            <CheckCircle2 size={15} color="#006939" />
          </div>
          <div className="kpi-value">{fmtInt(kpis.opinionsTotal)}</div>
          <div className="kpi-sub">
            <span className="delta-up">{fmtInt(kpis.opinionsCounts.Unmodified)} Unmodified ({fmtPct(unmodPct)})</span>
            <span>
              {fmtInt(kpis.opinionsCounts.Qualified)} Q · {fmtInt(kpis.opinionsCounts.Adverse)} A · {fmtInt(kpis.opinionsCounts.Disclaimer)} D
            </span>
          </div>
        </div>
      </div>

      {/* Executive KPI Grid - Row 2: Audit Findings & Compliance */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-header">
            <span>Audit Findings Flagged</span>
            <ShieldAlert size={15} color="#c8102e" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(kpis.findingsNcrAmount)}</div>
          <div className="kpi-sub">
            <span>NCR project/agency findings</span>
            <span>{fmtInt(kpis.findingsTotal)} total rows</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>COA Disallowances / Charges</span>
            <AlertTriangle size={15} color="#b8893a" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(kpis.disallowancesTotal)}</div>
          <div className="kpi-sub">
            <span>Uncollected receivables</span>
            <span>{fmtInt(kpis.disallowancesCount)} agencies</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Prior-Year Recs (NCR)</span>
            <FileText size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPct(kpis.priorRecsNcrImplRatePct)}</div>
          <div className="kpi-sub">
            <span>{fmtInt(kpis.priorRecsNcrImpl)} / {fmtInt(kpis.priorRecsNcrTotal)} implemented</span>
            <span>{fmtInt(kpis.priorRecsTotalRows)} total units</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Overdrafts &amp; Commitment Fees</span>
            <AlertTriangle size={15} color="#b42525" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(kpis.overdraftTotal)}</div>
          <div className="kpi-sub">
            <span>Allotment overdrafts (Sched 4)</span>
            <span>Loan fees: {fmtPhpCompact(kpis.commitmentFeesTotal)}</span>
          </div>
        </div>
      </div>

      {/* Visual Charts */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Top 12 Departments by Scale (₱ Billions)</h2>
              <p className="card-subtitle">Compare budget execution, balance sheet assets, and operating performance.</p>
            </div>
            <div className="pill-group">
              <button
                type="button"
                className={`pill-btn ${deptChartMode === 'budget' ? 'active' : ''}`}
                onClick={() => setDeptChartMode('budget')}
              >
                Budget
              </button>
              <button
                type="button"
                className={`pill-btn ${deptChartMode === 'balance' ? 'active' : ''}`}
                onClick={() => setDeptChartMode('balance')}
              >
                Assets &amp; PPE
              </button>
              <button
                type="button"
                className={`pill-btn ${deptChartMode === 'performance' ? 'active' : ''}`}
                onClick={() => setDeptChartMode('performance')}
              >
                Rev &amp; Exp
              </button>
            </div>
          </div>
          <div className="card-body" style={{ height: 390 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={deptChartData}
                layout="vertical"
                margin={{ top: 6, right: 20, left: 10, bottom: 6 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf5" />
                <XAxis type="number" tickFormatter={(v) => `₱${v}B`} style={{ fontSize: 11 }} />
                <YAxis type="category" dataKey="code" width={88} style={{ fontSize: 11, fontFamily: 'var(--font-mono)' }} />
                <Tooltip
                  formatter={(value) => [`₱${fmtInt(Number(value))}B`, undefined]}
                  labelFormatter={(label) => {
                    const hit = deptChartData.find((d) => d.code === label);
                    return hit ? `${hit.code} — ${hit.name}` : String(label);
                  }}
                />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                {deptChartMode === 'budget' && (
                  <>
                    <Bar dataKey="Allotments" fill="#0b4fd9" />
                    <Bar dataKey="Obligations" fill="#4a6b5a" />
                    <Bar dataKey="Disbursements" fill="#b8893a" />
                  </>
                )}
                {deptChartMode === 'balance' && (
                  <>
                    <Bar dataKey="Assets" fill="#0b4fd9" />
                    <Bar dataKey="PPE" name="Property, Plant & Equip." fill="#4a6b5a" />
                  </>
                )}
                {deptChartMode === 'performance' && (
                  <>
                    <Bar dataKey="Revenue" fill="#006939" />
                    <Bar dataKey="Expenses" fill="#c8102e" />
                  </>
                )}
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">
                {rightChartMode === 'findings'
                  ? 'Top Flagged Audit Observation Categories (₱ Billions)'
                  : `CY ${year} Audit Opinions by Scope`}
              </h2>
              <p className="card-subtitle">
                {rightChartMode === 'findings'
                  ? 'Aggregate peso exposure cited in Part VII NCR audit observations.'
                  : 'Unmodified vs. Modified opinions across NCR Clusters, Regional SUCs, and Regional SAAs.'}
              </p>
            </div>
            <div className="pill-group">
              <button
                type="button"
                className={`pill-btn ${rightChartMode === 'findings' ? 'active' : ''}`}
                onClick={() => setRightChartMode('findings')}
              >
                Findings (₱B)
              </button>
              <button
                type="button"
                className={`pill-btn ${rightChartMode === 'opinions' ? 'active' : ''}`}
                onClick={() => setRightChartMode('opinions')}
              >
                Opinions
              </button>
            </div>
          </div>
          <div className="card-body" style={{ height: 390 }}>
            <ResponsiveContainer width="100%" height="100%">
              {rightChartMode === 'findings' ? (
                <BarChart
                  data={findingsChartData}
                  layout="vertical"
                  margin={{ top: 6, right: 20, left: 10, bottom: 6 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf5" />
                  <XAxis type="number" tickFormatter={(v) => `₱${v}B`} style={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="label" width={175} style={{ fontSize: 10.5 }} />
                  <Tooltip
                    formatter={(value) => [`₱${Number(value).toFixed(2)}B`, 'Flagged Amount']}
                    labelFormatter={(label) => {
                      const hit = findingsChartData.find((d) => d.label === label);
                      return hit ? `${hit.fullTitle} (${hit.count} items)` : String(label);
                    }}
                  />
                  <Bar dataKey="AmountB" name="Flagged Amount (₱B)" fill="#c8102e" />
                </BarChart>
              ) : (
                <BarChart
                  data={opinionsChartData}
                  layout="vertical"
                  margin={{ top: 16, right: 20, left: 10, bottom: 16 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#e6ecf5" />
                  <XAxis type="number" style={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="scope" width={120} style={{ fontSize: 12 }} />
                  <Tooltip />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Unmodified" stackId="op" fill="#006939" />
                  <Bar dataKey="Qualified" stackId="op" fill="#b8893a" />
                  <Bar dataKey="Adverse" stackId="op" fill="#c8102e" />
                  <Bar dataKey="Disclaimer" stackId="op" fill="#4d5b74" />
                </BarChart>
              )}
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* 6-Tab Interactive Explorer */}
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">CY {year} National Government Explorer</h2>
            <p className="card-subtitle">
              Inspect reconstructed department financial statements, individual agency dossiers, Part VII audit findings, opinions, prior-year recommendations, and compliance schedules.
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
            <div className="pill-group" style={{ flexWrap: 'wrap' }}>
              <button type="button" className={`pill-btn ${activeTab === 'departments' ? 'active' : ''}`} onClick={() => switchTab('departments')}>
                Departments ({kpis.departmentCount})
              </button>
              <button type="button" className={`pill-btn ${activeTab === 'agencies' ? 'active' : ''}`} onClick={() => switchTab('agencies')}>
                Agencies ({fmtInt(kpis.agencyCount)})
              </button>
              <button type="button" className={`pill-btn ${activeTab === 'findings' ? 'active' : ''}`} onClick={() => switchTab('findings')}>
                Audit Findings ({fmtInt(kpis.findingsTotal)})
              </button>
              <button type="button" className={`pill-btn ${activeTab === 'opinions' ? 'active' : ''}`} onClick={() => switchTab('opinions')}>
                Audit Opinions ({fmtInt(kpis.opinionsTotal)})
              </button>
              <button type="button" className={`pill-btn ${activeTab === 'recs' ? 'active' : ''}`} onClick={() => switchTab('recs')}>
                Prior-Year Recs ({fmtInt(kpis.priorRecsTotalRows)})
              </button>
              <button type="button" className={`pill-btn ${activeTab === 'compliance' ? 'active' : ''}`} onClick={() => switchTab('compliance')}>
                Compliance Schedules
              </button>
            </div>
            <button type="button" className="btn" onClick={handleExportActiveCsv}>
              <Download size={14} />
              CSV
            </button>
          </div>
        </div>

        {/* Dynamic Toolbar */}
        <div className="toolbar">
          <div className="search-box">
            <Search size={15} />
            <input
              type="text"
              value={q}
              placeholder={
                activeTab === 'departments'
                  ? 'Filter departments...'
                  : activeTab === 'agencies'
                  ? 'Search agency, acronym, or department...'
                  : activeTab === 'findings'
                  ? 'Search observation, agency, or project...'
                  : activeTab === 'opinions'
                  ? 'Search agency, cluster/region, or modified opinion reason...'
                  : activeTab === 'recs'
                  ? 'Search agency, cluster/region, or remarks...'
                  : 'Search agency, department, act, or loan...'
              }
              onChange={(e) => {
                setQ(e.target.value);
                setPage(0);
              }}
            />
          </div>

          {activeTab === 'departments' && (
            <select
              className="filter-select"
              value={deptSort}
              onChange={(e) => setDeptSort(e.target.value as typeof deptSort)}
            >
              <option value="assets">Sort: Total Assets</option>
              <option value="allotments">Sort: Budget Allotments</option>
              <option value="disbursements">Sort: Disbursements</option>
              <option value="expenses">Sort: Operating Expenses</option>
              <option value="disallowances">Sort: Disallowances</option>
            </select>
          )}

          {activeTab === 'agencies' && (
            <>
              <select
                className="filter-select"
                value={agDeptFilter}
                onChange={(e) => {
                  setAgDeptFilter(e.target.value);
                  setPage(0);
                }}
              >
                <option value="all">All 36 Departments</option>
                {bundle.departments.map((d) => (
                  <option key={d.id} value={String(d.id)}>
                    {d.code} — {d.name}
                  </option>
                ))}
              </select>
              <select
                className="filter-select"
                value={agOpinionFilter}
                onChange={(e) => {
                  setAgOpinionFilter(e.target.value);
                  setPage(0);
                }}
              >
                <option value="all">All Opinions</option>
                <option value="Unmodified">Unmodified</option>
                <option value="Qualified">Qualified</option>
                <option value="Adverse">Adverse</option>
                <option value="Disclaimer">Disclaimer</option>
              </select>
              <select
                className="filter-select"
                value={agSort}
                onChange={(e) => {
                  setAgSort(e.target.value as typeof agSort);
                  setPage(0);
                }}
              >
                <option value="allotments">Sort: Allotments</option>
                <option value="disbursementRatePct">Sort: Disbursement %</option>
                <option value="disallowances">Sort: Disallowances</option>
                <option value="ppe">Sort: PPE</option>
                <option value="expenses">Sort: Operating Expenses</option>
                <option value="findingsAmount">Sort: Findings Flagged</option>
                <option value="priorRecsImplRatePct">Sort: Prior Recs Impl %</option>
              </select>
            </>
          )}

          {activeTab === 'findings' && (
            <>
              <select
                className="filter-select"
                value={findScope}
                onChange={(e) => {
                  setFindScope(e.target.value);
                  setFindCategory('all');
                  setPage(0);
                }}
              >
                <option value="all">All Scopes</option>
                <option value="ncr_nga">NCR Agencies</option>
                <option value="common_financial">Common Financial (A–I)</option>
                <option value="regional_suc">Regional SUCs</option>
                <option value="regional_saa">Regional SAAs</option>
              </select>
              <select
                className="filter-select"
                style={{ maxWidth: 320 }}
                value={findCategory}
                onChange={(e) => {
                  setFindCategory(e.target.value);
                  setPage(0);
                }}
              >
                <option value="all">All Finding Categories</option>
                {bundle.findingsCategories
                  .filter((c) => findScope === 'all' || c.scope === findScope)
                  .map((c, idx) => {
                    const val = `${c.scope}::${c.categoryNo ?? ''}::${c.categoryTitle}`;
                    const label = `${c.categoryNo ? `#${c.categoryNo} ` : ''}${c.categoryTitle.slice(0, 56)}${c.categoryTitle.length > 56 ? '…' : ''} (${c.count})`;
                    return (
                      <option key={`${val}-${idx}`} value={val}>
                        {label}
                      </option>
                    );
                  })}
              </select>
              <select
                className="filter-select"
                value={findSort}
                onChange={(e) => setFindSort(e.target.value as typeof findSort)}
              >
                <option value="amount">Sort: Highest Amount</option>
                <option value="page">Sort: PDF Page Order</option>
              </select>
            </>
          )}

          {activeTab === 'opinions' && (
            <>
              <select
                className="filter-select"
                value={opScope}
                onChange={(e) => {
                  setOpScope(e.target.value);
                  setPage(0);
                }}
              >
                <option value="all">All Scopes ({kpis.opinionsTotal})</option>
                <option value="ncr_cluster">NCR Clusters (200)</option>
                <option value="regional_suc">Regional SUCs (113)</option>
                <option value="regional_saa">Regional SAAs (7)</option>
              </select>
              <select
                className="filter-select"
                value={opFilter}
                onChange={(e) => {
                  setOpFilter(e.target.value);
                  setPage(0);
                }}
              >
                <option value="all">All Opinion Types</option>
                <option value="Unmodified">Unmodified ({kpis.opinionsCounts.Unmodified})</option>
                <option value="Qualified">Qualified ({kpis.opinionsCounts.Qualified})</option>
                <option value="Adverse">Adverse ({kpis.opinionsCounts.Adverse})</option>
                <option value="Disclaimer">Disclaimer ({kpis.opinionsCounts.Disclaimer})</option>
              </select>
            </>
          )}

          {activeTab === 'recs' && (
            <>
              <select
                className="filter-select"
                value={recScope}
                onChange={(e) => {
                  setRecScope(e.target.value);
                  setPage(0);
                }}
              >
                <option value="all">All Scopes</option>
                <option value="ncr_cluster">NCR Clusters</option>
                <option value="regional_suc">Regional SUCs</option>
                <option value="regional_saa">Regional SAAs</option>
              </select>
              <select
                className="filter-select"
                value={recSort}
                onChange={(e) => setRecSort(e.target.value as typeof recSort)}
              >
                <option value="notImplDesc">Sort: Most Unimplemented</option>
                <option value="implAsc">Sort: Lowest Impl %</option>
                <option value="implDesc">Sort: Highest Impl %</option>
                <option value="totalDesc">Sort: Most Total Recs</option>
              </select>
            </>
          )}

          {activeTab === 'compliance' && (
            <div className="pill-group">
              <button
                type="button"
                className={`pill-btn ${compTab === 'disallowances' ? 'active' : ''}`}
                onClick={() => { setCompTab('disallowances'); setPage(0); }}
              >
                Disallowances ({bundle.compliance.disallowances.length})
              </button>
              <button
                type="button"
                className={`pill-btn ${compTab === 'overdrafts' ? 'active' : ''}`}
                onClick={() => { setCompTab('overdrafts'); setPage(0); }}
              >
                Overdrafts ({bundle.compliance.overdrafts.length})
              </button>
              <button
                type="button"
                className={`pill-btn ${compTab === 'commitmentFees' ? 'active' : ''}`}
                onClick={() => { setCompTab('commitmentFees'); setPage(0); }}
              >
                Commitment Fees ({bundle.compliance.commitmentFees.length})
              </button>
            </div>
          )}
        </div>

        {/* TAB 1: DEPARTMENTS */}
        {activeTab === 'departments' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Department / Office</th>
                  <th className="num">Agencies</th>
                  <th className="num">Total Assets</th>
                  <th className="num">Net Assets</th>
                  <th className="num">Revenue</th>
                  <th className="num">Op. Expenses</th>
                  <th className="num">Allotments</th>
                  <th className="num">Disbursed %</th>
                  <th className="num">Disallowances</th>
                  <th style={{ width: 64 }} />
                </tr>
              </thead>
              <tbody>
                {filteredDepts.slice(page * pageSize, (page + 1) * pageSize).map((d) => {
                  const canOpen = /^[a-z0-9-]+$/i.test(d.code);
                  return (
                    <tr
                      key={d.id}
                      className={canOpen ? 'clickable' : undefined}
                      onClick={canOpen ? () => onOpenDepartment(d.code.toLowerCase(), year) : undefined}
                    >
                      <td>
                        <div className="cell-primary">
                          <span className="badge badge-nga" style={{ marginRight: 8 }}>{d.code}</span>
                          {d.name}
                        </div>
                        <div className="cell-secondary">
                          Opinions: {d.opinions.Unmodified} UM · {d.opinions.Qualified} Q
                          {d.opinions.Adverse ? ` · ${d.opinions.Adverse} A` : ''}
                          {d.opinions.Disclaimer ? ` · ${d.opinions.Disclaimer} D` : ''}
                        </div>
                      </td>
                      <td className="num">{fmtInt(d.agencyCount)}</td>
                      <td className="num" style={{ fontWeight: 600 }}>{fmtPhpCompact(d.assets)}</td>
                      <td className="num">{fmtPhpCompact(d.netAssets)}</td>
                      <td className="num">{fmtPhpCompact(d.revenue)}</td>
                      <td className="num">{fmtPhpCompact(d.expenses)}</td>
                      <td className="num">{fmtPhpCompact(d.allotments)}</td>
                      <td className="num">{fmtPct(d.disbursementRatePct)}</td>
                      <td className="num">{fmtPhpCompact(d.disallowances)}</td>
                      <td className="num">
                        {canOpen && (
                          <span className="nga-inline-link" style={{ display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                            Open <ArrowRight size={13} />
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* TAB 2: AGENCIES */}
        {activeTab === 'agencies' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: 28 }} />
                  <th>Agency</th>
                  <th>Dept</th>
                  <th className="num">Allotments</th>
                  <th className="num">Disbursed</th>
                  <th className="num">Disb %</th>
                  <th className="num">PPE</th>
                  <th className="num">Disallowances</th>
                  <th>Opinion</th>
                  <th className="num">Prior Recs</th>
                  <th className="num">Findings</th>
                </tr>
              </thead>
              <tbody>
                {filteredAgencies.slice(page * pageSize, (page + 1) * pageSize).map((a: NgaAgencyRow) => {
                  const isExpanded = expandedAgencyId === a.id;
                  const linkedFindings = findingsByAgencyId.get(a.id) ?? [];
                  const reasons = renderBullets(a.modifiedReasons);
                  return (
                    <Fragment key={a.id}>
                      <tr
                        className="clickable"
                        onClick={() => setExpandedAgencyId(isExpanded ? null : a.id)}
                      >
                        <td>{isExpanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}</td>
                        <td>
                          <div className="cell-primary">
                            {a.name}
                            {a.acronym ? (
                              <span className="mono" style={{ marginLeft: 6, fontSize: 11, color: 'var(--ed-ink-3)' }}>
                                ({a.acronym})
                              </span>
                            ) : null}
                          </div>
                          <div className="cell-secondary">{a.address || a.deptName}</div>
                        </td>
                        <td><span className="badge badge-other">{a.deptCode}</span></td>
                        <td className="num">{fmtPhpCompact(a.allotments)}</td>
                        <td className="num">{fmtPhpCompact(a.disbursements)}</td>
                        <td className="num">{fmtPct(a.disbursementRatePct)}</td>
                        <td className="num">{fmtPhpCompact(a.ppe)}</td>
                        <td className="num" style={{ fontWeight: (a.disallowances ?? 0) > 0 ? 600 : 400 }}>
                          {fmtPhpCompact(a.disallowances)}
                        </td>
                        <td>
                          {a.opinion ? (
                            <span className={opinionBadgeClass(a.opinion)}>{a.opinion}</span>
                          ) : (
                            '—'
                          )}
                        </td>
                        <td className="num">
                          {a.priorRecsTotal != null ? `${fmtPct(a.priorRecsImplRatePct)}` : '—'}
                        </td>
                        <td className="num">
                          {a.findingsCount > 0 ? `${a.findingsCount} (${fmtPhpCompact(a.findingsAmount)})` : '—'}
                        </td>
                      </tr>
                      {isExpanded && (
                        <tr key={`${a.id}-dossier`}>
                          <td colSpan={11} className="nga-expand-cell">
                            <div className="nga-expand-panel">
                              <div className="nga-expand-head">
                                <div>
                                  <div className="eyebrow">{a.deptName} · Agency Audit &amp; Financial Dossier</div>
                                  <h3 style={{ margin: '4px 0 2px', fontSize: 17 }}>
                                    {a.name} {a.acronym ? `(${a.acronym})` : ''}
                                  </h3>
                                  {a.address && (
                                    <div style={{ fontSize: 12, color: 'var(--ed-ink-3)' }}>{a.address}</div>
                                  )}
                                </div>
                                {a.opinion && (
                                  <span className={opinionBadgeClass(a.opinion)} style={{ fontSize: 12, padding: '5px 10px' }}>
                                    CY {year} Opinion: {a.opinion}
                                  </span>
                                )}
                              </div>

                              <div className="nga-dossier-grid">
                                <div className="nga-dossier-box">
                                  <div className="eyebrow">Budget Execution (SAAODB)</div>
                                  <dl className="nga-kv">
                                    <div><dt>Appropriations</dt><dd>{fmtPhpCompact(a.appropriations)}</dd></div>
                                    <div><dt>Allotments</dt><dd>{fmtPhpCompact(a.allotments)}</dd></div>
                                    <div><dt>Obligations</dt><dd>{fmtPhpCompact(a.obligations)} ({fmtPct(a.obligationRatePct)})</dd></div>
                                    <div><dt>Disbursements</dt><dd>{fmtPhpCompact(a.disbursements)} ({fmtPct(a.disbursementRatePct)})</dd></div>
                                    <div><dt>Unobligated Allotments</dt><dd>{fmtPhpCompact(a.unobligated)}</dd></div>
                                    <div><dt>Unpaid Obligations</dt><dd>{fmtPhpCompact(a.unpaid)}</dd></div>
                                  </dl>
                                </div>

                                <div className="nga-dossier-box">
                                  <div className="eyebrow">Major Schedules (Vol. II Part VIII)</div>
                                  <dl className="nga-kv">
                                    <div><dt>Cash &amp; Equivalents</dt><dd>{fmtPhpCompact(a.cash)}</dd></div>
                                    <div><dt>Net Receivables</dt><dd>{fmtPhpCompact(a.receivables)}</dd></div>
                                    <div><dt>Disallowances / Charges</dt><dd>{fmtPhpCompact(a.disallowances)}</dd></div>
                                    <div><dt>Unliquidated Advances</dt><dd>{fmtPhpCompact(a.advances)}</dd></div>
                                    <div><dt>Property, Plant &amp; Equip.</dt><dd>{fmtPhpCompact(a.ppe)}</dd></div>
                                    <div><dt>Revenue / Op. Expenses</dt><dd>{fmtPhpCompact(a.revenue)} / {fmtPhpCompact(a.expenses)}</dd></div>
                                  </dl>
                                </div>

                                <div className="nga-dossier-box">
                                  <div className="eyebrow">Prior-Year Audit Recommendations</div>
                                  {a.priorRecsTotal != null ? (
                                    <dl className="nga-kv">
                                      <div><dt>Total Tracked</dt><dd>{fmtInt(a.priorRecsTotal)}</dd></div>
                                      <div><dt>Implemented / Closed</dt><dd>{fmtInt(a.priorRecsImpl)} ({fmtPct(a.priorRecsImplRatePct)})</dd></div>
                                      <div><dt>Not Implemented</dt><dd>{fmtInt(a.priorRecsNotImpl)}</dd></div>
                                      {a.priorRecsReiterated != null && (
                                        <div><dt>Reiterated / Restated / NRI</dt><dd>{a.priorRecsReiterated} / {a.priorRecsRestated} / {a.priorRecsNotReiterated}</dd></div>
                                      )}
                                    </dl>
                                  ) : (
                                    <p style={{ fontSize: 12.5, color: 'var(--ed-ink-3)', margin: '8px 0 0' }}>
                                      No standalone Part VIII scorecard linked.
                                    </p>
                                  )}
                                </div>
                              </div>

                              {reasons.length > 0 && (
                                <div className="nga-reasons-box">
                                  <div className="eyebrow" style={{ marginBottom: 6 }}>
                                    Reasons for {a.opinion} Opinion ({reasons.length})
                                  </div>
                                  <ul className="nga-bullets">
                                    {reasons.map((rs, i) => (
                                      <li key={i}>{rs}</li>
                                    ))}
                                  </ul>
                                </div>
                              )}

                              {linkedFindings.length > 0 && (
                                <div className="findings-panel">
                                  <div className="eyebrow" style={{ marginBottom: 8 }}>
                                    Part VII Audit Observations Linked to Agency ({linkedFindings.length})
                                  </div>
                                  <div className="finding-list">
                                    {linkedFindings.map((f) => (
                                      <div key={f.id} className="finding-card">
                                        <div className="finding-card-top">
                                          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
                                            {f.categoryNo && <span className="badge badge-nga">Cat #{f.categoryNo}</span>}
                                            {f.projectOrFund && <span className="badge badge-other">{f.projectOrFund}</span>}
                                          </div>
                                          <span className="mono" style={{ fontSize: 12, fontWeight: 600 }}>
                                            {f.amount != null ? fmtPhpCompact(f.amount) : '—'} · p. {f.sourcePage}
                                          </span>
                                        </div>
                                        <p className="finding-text">{f.observation}</p>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              )}
                            </div>
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* TAB 3: AUDIT FINDINGS */}
        {activeTab === 'findings' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Scope &amp; Category</th>
                  <th>Agency / Entities</th>
                  <th>Project / Fund</th>
                  <th>Audit Observation</th>
                  <th className="num">Amount</th>
                  <th className="num">Page</th>
                </tr>
              </thead>
              <tbody>
                {filteredFindings.slice(page * pageSize, (page + 1) * pageSize).map((f) => {
                  const isLong = f.observation.length > 230;
                  const open = !!expandedFindingIds[f.id];
                  const shownText = isLong && !open ? `${f.observation.slice(0, 230)}…` : f.observation;
                  return (
                    <tr key={f.id}>
                      <td style={{ minWidth: 165 }}>
                        <span className="badge badge-nga">{fmtScopeLabel(f.scope)}</span>
                        <div className="cell-secondary" style={{ maxWidth: 200 }}>
                          {f.categoryNo ? `#${f.categoryNo} · ` : ''}{f.categoryTitle.slice(0, 72)}{f.categoryTitle.length > 72 ? '…' : ''}
                        </div>
                      </td>
                      <td style={{ minWidth: 130 }}>
                        <div className="cell-primary" style={{ fontSize: 13 }}>{f.agencyName || 'Multiple / Sectoral'}</div>
                        {f.agencyCount != null && (
                          <div className="cell-secondary">{fmtInt(f.agencyCount)} agencies</div>
                        )}
                      </td>
                      <td style={{ maxWidth: 210 }}>
                        {f.projectOrFund || '—'}
                      </td>
                      <td style={{ minWidth: 320, maxWidth: 460 }}>
                        <div style={{ lineHeight: 1.45, color: 'var(--ed-ink)' }}>{shownText}</div>
                        {isLong && (
                          <button
                            type="button"
                            className="nga-inline-link"
                            onClick={() =>
                              setExpandedFindingIds((prev) => ({ ...prev, [f.id]: !prev[f.id] }))
                            }
                          >
                            {open ? 'Show less' : 'Read full observation'}
                          </button>
                        )}
                        {f.recommendation && (
                          <div className="cell-secondary" style={{ marginTop: 6 }}>
                            <strong>Rec:</strong> {f.recommendation.slice(0, 180)}{f.recommendation.length > 180 ? '…' : ''}
                          </div>
                        )}
                      </td>
                      <td className="num" style={{ fontWeight: 600 }}>
                        {f.amount != null ? fmtPhpCompact(f.amount) : '—'}
                        {f.secondaryAmount != null && (
                          <div className="cell-secondary">Total: {fmtPhpCompact(f.secondaryAmount)}</div>
                        )}
                      </td>
                      <td className="num mono">p. {f.sourcePage}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* TAB 4: AUDIT OPINIONS */}
        {activeTab === 'opinions' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Agency</th>
                  <th>Scope &amp; Cluster / Region</th>
                  <th>Opinion</th>
                  <th>Reasons for Modified Opinion</th>
                  <th className="num">Page</th>
                </tr>
              </thead>
              <tbody>
                {filteredOpinions.slice(page * pageSize, (page + 1) * pageSize).map((o) => {
                  const bullets = renderBullets(o.reasonsText);
                  return (
                    <tr key={o.id}>
                      <td style={{ minWidth: 220 }}>
                        <div className="cell-primary">{o.agencyName}</div>
                        {o.deptCode && <div className="cell-secondary">Dept: {o.deptCode}</div>}
                      </td>
                      <td style={{ minWidth: 165 }}>
                        <span className="badge badge-other">{fmtScopeLabel(o.scope)}</span>
                        <div className="cell-secondary">{o.clusterOrRegion}</div>
                      </td>
                      <td>
                        <span className={opinionBadgeClass(o.opinion)}>{o.opinion}</span>
                      </td>
                      <td style={{ minWidth: 320 }}>
                        {bullets.length > 0 ? (
                          <ul className="nga-bullets" style={{ margin: 0 }}>
                            {bullets.map((b, i) => (
                              <li key={i}>{b}</li>
                            ))}
                          </ul>
                        ) : (
                          <span style={{ color: 'var(--ed-ink-3)', fontSize: 12 }}>Clean / Unmodified</span>
                        )}
                      </td>
                      <td className="num mono">p. {o.sourcePage}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* TAB 5: PRIOR-YEAR RECS */}
        {activeTab === 'recs' && (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Agency</th>
                  <th>Scope &amp; Cluster / Region</th>
                  <th className="num">Total</th>
                  <th className="num">Implemented</th>
                  <th className="num">Not Impl.</th>
                  <th className="num">REI / RES / NRI</th>
                  <th style={{ minWidth: 130 }}>Impl. Rate</th>
                  <th>Remarks</th>
                </tr>
              </thead>
              <tbody>
                {filteredRecs.slice(page * pageSize, (page + 1) * pageSize).map((r) => {
                  const pct = r.implRatePct ?? 0;
                  return (
                    <tr key={r.id}>
                      <td style={{ minWidth: 210 }}>
                        <div className="cell-primary">{r.agencyName}</div>
                        {r.deptCode && <div className="cell-secondary">Dept: {r.deptCode}</div>}
                      </td>
                      <td style={{ minWidth: 150 }}>
                        <span className="badge badge-other">{fmtScopeLabel(r.scope)}</span>
                        <div className="cell-secondary">{r.clusterOrRegion}</div>
                      </td>
                      <td className="num">{fmtInt(r.total)}</td>
                      <td className="num" style={{ fontWeight: 600, color: 'var(--ed-success)' }}>{fmtInt(r.implemented)}</td>
                      <td className="num" style={{ color: r.notImplemented > 0 ? 'var(--ed-error)' : undefined }}>{fmtInt(r.notImplemented)}</td>
                      <td className="num mono">
                        {r.reiterated != null ? `${r.reiterated} / ${r.restated} / ${r.notReiterated}` : '—'}
                      </td>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <div className="nga-progress-track">
                            <div
                              className="nga-progress-fill"
                              style={{
                                width: `${Math.min(100, Math.max(0, pct))}%`,
                                background: pct >= 70 ? '#006939' : pct >= 45 ? '#0b4fd9' : '#b8893a',
                              }}
                            />
                          </div>
                          <span className="mono" style={{ fontSize: 11.5 }}>{fmtPct(pct)}</span>
                        </div>
                      </td>
                      <td style={{ maxWidth: 280, fontSize: 12, color: 'var(--ed-ink-3)' }}>
                        {r.remarks || '—'}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* TAB 6: COMPLIANCE SCHEDULES */}
        {activeTab === 'compliance' && (
          <div className="table-wrap">
            {compTab === 'disallowances' && (
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Agency</th>
                    <th>Department</th>
                    <th>Opinion</th>
                    <th className="num">Disallowances / Charges</th>
                    <th className="num">Unliquidated Advances</th>
                  </tr>
                </thead>
                <tbody>
                  {(filteredCompliance as typeof bundle.compliance.disallowances)
                    .slice(page * pageSize, (page + 1) * pageSize)
                    .map((d) => (
                      <tr key={d.agencyId}>
                        <td><div className="cell-primary">{d.agencyName}</div></td>
                        <td><span className="badge badge-other" style={{ marginRight: 6 }}>{d.deptCode}</span>{d.deptName}</td>
                        <td>{d.opinion ? <span className={opinionBadgeClass(d.opinion)}>{d.opinion}</span> : '—'}</td>
                        <td className="num" style={{ fontWeight: 700 }}>{fmtPhpCompact(d.amount)}</td>
                        <td className="num">{fmtPhpCompact(d.advances)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            )}

            {compTab === 'overdrafts' && (
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Agency</th>
                    <th>Department</th>
                    <th>Law / Act</th>
                    <th className="num">PS</th>
                    <th className="num">MOOE</th>
                    <th className="num">FinEx</th>
                    <th className="num">CO</th>
                    <th className="num">Total Overdraft</th>
                  </tr>
                </thead>
                <tbody>
                  {(filteredCompliance as typeof bundle.compliance.overdrafts)
                    .slice(page * pageSize, (page + 1) * pageSize)
                    .map((o) => (
                      <tr key={o.id}>
                        <td><div className="cell-primary">{o.agencyName}</div></td>
                        <td>{o.deptName}</td>
                        <td className="mono">{o.actCode || '—'}</td>
                        <td className="num">{fmtPhpCompact(o.ps)}</td>
                        <td className="num">{fmtPhpCompact(o.mooe)}</td>
                        <td className="num">{fmtPhpCompact(o.finex)}</td>
                        <td className="num">{fmtPhpCompact(o.co)}</td>
                        <td className="num" style={{ fontWeight: 700 }}>{fmtPhpCompact(o.total)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            )}

            {compTab === 'commitmentFees' && (
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Availing Agency</th>
                    <th>Creditor</th>
                    <th>Project</th>
                    <th>Loan Account</th>
                    <th className="num">Fees Paid</th>
                    <th className="num">Page</th>
                  </tr>
                </thead>
                <tbody>
                  {(filteredCompliance as typeof bundle.compliance.commitmentFees)
                    .slice(page * pageSize, (page + 1) * pageSize)
                    .map((c) => (
                      <tr key={c.id}>
                        <td><div className="cell-primary">{c.availingAgency}</div></td>
                        <td>{c.creditor || '—'}</td>
                        <td style={{ maxWidth: 320 }}>{c.project || '—'}</td>
                        <td className="mono">{c.loanAccount || '—'}</td>
                        <td className="num" style={{ fontWeight: 700 }}>{fmtPhpCompact(c.amount)}</td>
                        <td className="num mono">p. {c.sourcePage}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        <div className="pagination">
          <span>
            Showing {activeListCount === 0 ? 0 : fmtInt(page * pageSize + 1)}–
            {fmtInt(Math.min(activeListCount, (page + 1) * pageSize))} of {fmtInt(activeListCount)}
          </span>
          <div style={{ display: 'flex', gap: 6 }}>
            <button type="button" className="btn" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
              Previous
            </button>
            <span style={{ alignSelf: 'center', padding: '0 8px' }}>
              Page {page + 1} / {totalPages}
            </span>
            <button
              type="button"
              className="btn"
              disabled={page + 1 >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </button>
          </div>
        </div>
      </div>

      {/* Provenance & SPF Footnote */}
      <div className="ed-scope-banner" style={{ marginTop: 18 }}>
        <FileText size={16} color="#0b4fd9" style={{ flexShrink: 0, marginTop: 2 }} />
        <div>
          <strong>Source Provenance &amp; Reconciliation Notes:</strong> Extracted directly from COA CY {year} Annual Financial Report for the National Government
          ({meta.sources.map((s) => `${s.volume}: ${s.filename} (${s.pages} pp., sha256:${s.sha256})`).join(' · ')}).{' '}
          {meta.reconciliation.appropriationsSpfNote}
        </div>
      </div>
    </div>
  );
}

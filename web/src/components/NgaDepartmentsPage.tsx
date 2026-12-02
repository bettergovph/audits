import { useEffect, useMemo, useState } from 'react';
import {
  ArrowRight,
  Building2,
  Download,
  Landmark,
  Search,
  ShieldCheck,
} from 'lucide-react';
import type { NgaDepartmentIndexData } from '../types';
import { downloadCsv, fmtInt, fmtPct, fmtPhpCompact } from '../utils/format';

interface Props {
  loadNgaDepartments: () => Promise<NgaDepartmentIndexData | null>;
  onOpenDepartment: (slug: string, year?: number) => void;
}

type DeptSortKey =
  | 'latestAllotments'
  | 'latestAssets'
  | 'latestExpenses'
  | 'latestRevenue'
  | 'agencyCount'
  | 'name';

const CATEGORY_LABELS: Record<string, string> = {
  all: 'All Branches',
  executive: 'Executive',
  constitutional: 'Constitutional',
  legislative: 'Legislative',
  judiciary: 'Judiciary',
  sucs: 'SUCs',
  other: 'Other',
};

export function NgaDepartmentsPage({ loadNgaDepartments, onOpenDepartment }: Props) {
  const [data, setData] = useState<NgaDepartmentIndexData | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [categoryFilter, setCategoryFilter] = useState<string>('all');
  const [statusFilter, setStatusFilter] = useState<'active' | 'all'>('active');
  const [sortBy, setSortBy] = useState<DeptSortKey>('latestAllotments');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setLoadError(null);
    loadNgaDepartments()
      .then((res) => {
        if (cancelled) return;
        if (!res) setLoadError('Departments index dataset is unavailable.');
        setData(res);
        setLoading(false);
      })
      .catch((err) => {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : 'Failed to load departments index');
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [loadNgaDepartments]);

  const filtered = useMemo(() => {
    if (!data) return [];
    const ql = q.trim().toLowerCase();
    return data.departments
      .filter((d) => {
        if (statusFilter === 'active' && !d.isActive) return false;
        if (categoryFilter !== 'all' && d.category !== categoryFilter) return false;
        if (ql && !`${d.name} ${d.code} ${d.category}`.toLowerCase().includes(ql)) return false;
        return true;
      })
      .sort((a, b) => {
        if (sortBy === 'name') return a.name.localeCompare(b.name);
        const av = a[sortBy] ?? -Infinity;
        const bv = b[sortBy] ?? -Infinity;
        return Number(bv) - Number(av);
      });
  }, [data, q, categoryFilter, statusFilter, sortBy]);

  const kpiStats = useMemo(() => {
    if (!data) return null;
    const active = data.departments.filter((d) => d.isActive);
    const totalAssets = active.reduce((acc, d) => acc + (d.latestAssets ?? 0), 0);
    const totalAllotments = active.reduce((acc, d) => acc + (d.latestAllotments ?? 0), 0);
    const totalAgencies = active.reduce((acc, d) => acc + d.agencyCount, 0);
    const historicalCount = data.departments.length - active.length;
    return {
      activeCount: active.length,
      historicalCount,
      totalAssets,
      totalAllotments,
      totalAgencies,
    };
  }, [data]);

  const handleExportCsv = () => {
    downloadCsv(
      'coa-nga-departments-directory.csv',
      [
        'Code',
        'Department Name',
        'Category',
        'Status',
        'First Year',
        'Latest Year',
        'Agencies',
        'Latest Assets (PHP)',
        'Latest Liabilities (PHP)',
        'Latest Allotments (PHP)',
        'Obligation Rate (%)',
        'Latest Revenue (PHP)',
        'Latest Expenses (PHP)',
      ],
      filtered.map((d) => [
        d.code,
        d.name,
        d.category,
        d.isActive ? 'Active (CY 2025)' : 'Historical',
        d.firstYear,
        d.latestYear,
        d.agencyCount,
        d.latestAssets,
        d.latestLiabilities,
        d.latestAllotments,
        d.latestObligationRatePct,
        d.latestRevenue,
        d.latestExpenses,
      ])
    );
  };

  if (loading) {
    return (
      <div className="card">
        <div className="card-body">Loading National Government Departments directory…</div>
      </div>
    );
  }

  if (loadError || !data || !kpiStats) {
    return (
      <div className="ed-scope-banner" style={{ borderLeftColor: 'var(--ed-red)' }}>
        <strong>Unable to load Departments directory:</strong> {loadError ?? 'Dataset unavailable.'}
      </div>
    );
  }

  return (
    <div>
      {/* Editorial Masthead */}
      <section className="ed-masthead nga-masthead" style={{ marginTop: 22 }}>
        <div className="ed-masthead-inner">
          <div className="ed-masthead-meta">
            <span>National Government Agencies · By Department</span>
            <span>{kpiStats.activeCount} Active CY 2025 · {kpiStats.historicalCount} Historical Entities (CY 2001–2025)</span>
          </div>
          <h1 className="ed-masthead-title">
            National Government Departments Directory
          </h1>
          <p className="ed-masthead-lede">
            Select any Executive, Legislative, Judicial, Constitutional Department, or State University aggregate to open
            its dedicated multi-year dossier — complete with reconstructed Financial Statements, attached agencies, COA audit
            opinions, findings, and prior-year recommendations.
          </p>
        </div>
      </section>

      {/* KPI Strip */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-header">
            <span>Active CY 2025 Departments</span>
            <Landmark size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtInt(kpiStats.activeCount)}</div>
          <div className="kpi-sub">
            <span>+{kpiStats.historicalCount} historical predecessors</span>
            <span>2001–2025 series</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Attached Agencies &amp; Units</span>
            <Building2 size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtInt(kpiStats.totalAgencies)}</div>
          <div className="kpi-sub">
            <span>Across active CY 2025 portfolios</span>
            <span>Incl. SUCs &amp; ROs</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Combined CY 2025 Assets</span>
            <Landmark size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(kpiStats.totalAssets)}</div>
          <div className="kpi-sub">
            <span>Departmental balance sheets</span>
            <span>IPSAS normalized</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Combined CY 2025 Allotments</span>
            <ShieldCheck size={15} color="#006939" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(kpiStats.totalAllotments)}</div>
          <div className="kpi-sub">
            <span>Consolidated SAAODB</span>
            <span>Latest execution cycle</span>
          </div>
        </div>
      </div>

      {/* Directory Table Card */}
      <div className="card">
        <div className="toolbar">
          <div className="search-box">
            <Search size={15} className="search-icon" />
            <input
              type="text"
              placeholder="Search department name, acronym (e.g. DPWH, DepEd, DOH), or branch…"
              value={q}
              onChange={(e) => setQ(e.target.value)}
            />
          </div>

          <div className="pill-group" role="group" aria-label="Status filter">
            <button
              type="button"
              className={`pill-btn ${statusFilter === 'active' ? 'active' : ''}`}
              onClick={() => setStatusFilter('active')}
            >
              Active 2025 ({kpiStats.activeCount})
            </button>
            <button
              type="button"
              className={`pill-btn ${statusFilter === 'all' ? 'active' : ''}`}
              onClick={() => setStatusFilter('all')}
            >
              All incl. Historical ({data.count})
            </button>
          </div>

          <select
            className="filter-select"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            aria-label="Filter by branch"
          >
            {Object.entries(CATEGORY_LABELS).map(([k, label]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>

          <select
            className="filter-select"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as DeptSortKey)}
            aria-label="Sort departments"
          >
            <option value="latestAllotments">Sort: Latest Allotments</option>
            <option value="latestAssets">Sort: Latest Assets</option>
            <option value="latestExpenses">Sort: Latest Expenses</option>
            <option value="latestRevenue">Sort: Latest Revenue</option>
            <option value="agencyCount">Sort: Agency Count</option>
            <option value="name">Sort: Name (A–Z)</option>
          </select>

          <button type="button" className="btn" onClick={handleExportCsv}>
            <Download size={14} /> Export CSV
          </button>
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Department / Entity</th>
                <th>Branch</th>
                <th>Years</th>
                <th className="num">Agencies</th>
                <th className="num">Latest Assets</th>
                <th className="num">Latest Allotments</th>
                <th className="num">Oblig %</th>
                <th className="num">Latest Expenses</th>
                <th className="num">Opinions (UM/Tot)</th>
                <th style={{ width: 64 }} />
              </tr>
            </thead>
            <tbody>
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={10} style={{ textAlign: 'center', color: 'var(--ed-ink-3)', padding: 28 }}>
                    No departments match the current filter.
                  </td>
                </tr>
              ) : (
                filtered.map((d) => {
                  const opTot =
                    d.latestOpinions.Unmodified +
                    d.latestOpinions.Qualified +
                    d.latestOpinions.Adverse +
                    d.latestOpinions.Disclaimer;
                  return (
                    <tr
                      key={d.id}
                      className="clickable"
                      onClick={() => onOpenDepartment(d.slug, d.latestYear)}
                    >
                      <td>
                        <div className="cell-primary">
                          <span className="badge badge-nga" style={{ marginRight: 8 }}>
                            {d.code}
                          </span>
                          {d.name}
                          {!d.isActive && (
                            <span className="badge badge-other" style={{ marginLeft: 8 }}>
                              Historical
                            </span>
                          )}
                        </div>
                      </td>
                      <td style={{ textTransform: 'capitalize', fontSize: 12.5, color: 'var(--ed-ink-2)' }}>
                        {d.category}
                      </td>
                      <td className="mono" style={{ fontSize: 12, whiteSpace: 'nowrap' }}>
                        {d.firstYear}–{d.latestYear}
                      </td>
                      <td className="num">{fmtInt(d.agencyCount)}</td>
                      <td className="num" style={{ fontWeight: 600 }}>
                        {fmtPhpCompact(d.latestAssets)}
                      </td>
                      <td className="num">{fmtPhpCompact(d.latestAllotments)}</td>
                      <td className="num">{fmtPct(d.latestObligationRatePct)}</td>
                      <td className="num">{fmtPhpCompact(d.latestExpenses)}</td>
                      <td className="num">
                        {opTot > 0 ? `${d.latestOpinions.Unmodified} / ${opTot}` : '—'}
                      </td>
                      <td className="num">
                        <span className="nga-inline-link" style={{ display: 'inline-flex', alignItems: 'center', gap: 3 }}>
                          Open <ArrowRight size={13} />
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

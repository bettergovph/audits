import { useMemo, useState } from 'react';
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
import { Search } from 'lucide-react';
import type { DirectoryEntry, OverviewData } from '../types';
import {
  fmtInt,
  fmtPct,
  fmtPhpCompact,
  fmtTierLabel,
  opinionBadgeClass,
  tierBadgeClass,
} from '../utils/format';

interface Props {
  overview: OverviewData;
  directory: DirectoryEntry[];
  onOpenLgu: (slug: string) => void;
}

export function OpinionsTab({ overview, directory, onOpenLgu }: Props) {
  const [opFilter, setOpFilter] = useState<string>('Unmodified');
  const [regionFilter, setRegionFilter] = useState<string>('all');
  const [q, setQ] = useState('');

  const regionChart = useMemo(() => {
    return overview.regionsMeta
      .slice()
      .sort((a, b) => b.unmodifiedRate2025 - a.unmodifiedRate2025)
      .map((r) => ({
        name: r.shortName,
        unmodifiedRate: r.unmodifiedRate2025,
      }));
  }, [overview.regionsMeta]);

  const matchingLgus = useMemo(() => {
    const ql = q.trim().toLowerCase();
    return directory
      .filter((d) => {
        if (!d.latestOpinion) return false;
        if (opFilter !== 'all' && d.latestOpinion !== opFilter) return false;
        if (regionFilter !== 'all' && d.region !== regionFilter) return false;
        if (ql && !`${d.name} ${d.province}`.toLowerCase().includes(ql)) return false;
        return true;
      })
      .slice(0, 120);
  }, [directory, opFilter, regionFilter, q]);

  return (
    <div>
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title">National Audit Opinion Breakdown (2017–2025)</h3>
          </div>
          <div className="card-body">
            <div style={{ width: '100%', height: 320 }}>
              <ResponsiveContainer>
                <BarChart data={overview.opinionsByYear.filter((o) => o.year >= 2017)}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" />
                  <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Unmodified" stackId="a" fill="#006939" />
                  <Bar dataKey="Qualified" stackId="a" fill="#d99b26" />
                  <Bar dataKey="Adverse" stackId="a" fill="#c8102e" />
                  <Bar dataKey="Disclaimer" stackId="a" fill="#5c6c84" />
                  <Bar dataKey="Not Audited" stackId="a" fill="#cbd5e1" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title">FY 2025 Unmodified (Clean) Opinion Rate by Region</h3>
          </div>
          <div className="card-body">
            <div style={{ width: '100%', height: 320 }}>
              <ResponsiveContainer>
                <BarChart data={regionChart} layout="vertical" margin={{ left: 4, right: 20 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" horizontal={false} />
                  <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11 }} tickFormatter={(v) => `${v}%`} />
                  <YAxis type="category" dataKey="name" width={88} tick={{ fontSize: 11 }} />
                  <Tooltip formatter={(v: unknown) => [fmtPct(Number(v)), 'Unmodified Rate']} contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }} />
                  <Bar dataKey="unmodifiedRate" fill="#006939" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>

      {overview.findingsSummary && overview.findingsSummary.byCategory.length > 0 && (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Most Common COA Audit Findings Nationwide (CY 2017–2025)</h3>
              <p className="card-subtitle">
                {fmtInt(overview.findingsSummary.totalFindings)} specific audit findings extracted across{' '}
                {fmtInt(overview.findingsSummary.lguCountWithFindings)} Local Government Units. Click any LGU below to read its exact findings.
              </p>
            </div>
          </div>
          <div className="card-body">
            <div style={{ width: '100%', height: 320 }}>
              <ResponsiveContainer>
                <BarChart
                  data={overview.findingsSummary.byCategory}
                  layout="vertical"
                  margin={{ left: 8, right: 20, top: 4, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" horizontal={false} />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="category" width={165} tick={{ fontSize: 11 }} />
                  <Tooltip
                    formatter={(v: unknown) => [fmtInt(Number(v)), 'Findings']}
                    contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }}
                  />
                  <Bar dataKey="count" fill="#0b4fd9" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Browse Localities by Latest COA Audit Opinion</h3>
            <p className="card-subtitle">Click any LGU to inspect its multi-year opinion timeline, specific COA audit findings, and financial statements.</p>
          </div>
          <div className="pill-group">
            {['all', 'Unmodified', 'Qualified', 'Adverse', 'Disclaimer', 'Not Audited'].map((op) => (
              <button
                key={op}
                type="button"
                className={`pill-btn ${opFilter === op ? 'active' : ''}`}
                onClick={() => setOpFilter(op)}
              >
                {op === 'all' ? 'All' : op}
              </button>
            ))}
          </div>
        </div>

        <div className="toolbar">
          <div className="search-box">
            <Search size={15} />
            <input type="text" value={q} placeholder="Filter locality or province..." onChange={(e) => setQ(e.target.value)} />
          </div>
          <select className="filter-select" value={regionFilter} onChange={(e) => setRegionFilter(e.target.value)}>
            <option value="all">All Regions</option>
            {overview.regionsMeta.map((r) => (
              <option key={r.code} value={r.code}>{r.shortName}</option>
            ))}
          </select>
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Locality</th>
                <th>Tier</th>
                <th>Region</th>
                <th className="num">Latest Assets</th>
                <th className="num">Yrs Reported</th>
                <th>Latest Opinion</th>
                <th>Issues (Latest)</th>
              </tr>
            </thead>
            <tbody>
              {matchingLgus.map((d) => {
                const cnt = d.latestFindingsCount ?? 0;
                return (
                  <tr key={d.slug} className="clickable" onClick={() => onOpenLgu(d.slug)}>
                    <td>
                      <div className="cell-primary">{d.name}</div>
                      <div className="cell-secondary">{d.province || 'Provincial / Independent'}</div>
                    </td>
                    <td><span className={tierBadgeClass(d.type)}>{fmtTierLabel(d.type)}</span></td>
                    <td className="mono">{d.region}</td>
                    <td className="num" style={{ fontWeight: 600 }}>{fmtPhpCompact(d.latestAssets)}</td>
                    <td className="num">{fmtInt(d.yearsCount)}</td>
                    <td><span className={opinionBadgeClass(d.latestOpinion)}>{d.latestOpinion}</span></td>
                    <td className="mono" style={{ fontSize: 11.5 }}>
                      {cnt > 0
                        ? `${cnt} ${cnt === 1 ? 'issue' : 'issues'}`
                        : d.latestOpinion === 'Unmodified'
                          ? 'Clean'
                          : '—'}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

import { useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowRight, Building2, CheckCircle2, Info, Landmark, TrendingUp, Users } from 'lucide-react';
import type { NationalYearSummary, OverviewData } from '../types';
import { fmtInt, fmtPct, fmtPhpCompact, fmtTierLabel, opinionBadgeClass, tierBadgeClass } from '../utils/format';

interface Props {
  overview: OverviewData;
  onOpenLgu: (slug: string) => void;
  onOpenRegion: (code: string) => void;
  onOpenYear: (year: number) => void;
  onJumpTab: (view: 'directory' | 'regions' | 'opinions' | 'methodology') => void;
}

type TierFilter = 'all' | 'province' | 'city' | 'municipality' | 'barangay';

export function OverviewTab({ overview, onOpenLgu, onOpenRegion, onOpenYear, onJumpTab }: Props) {
  const [tier, setTier] = useState<TierFilter>('all');
  const [highlightKind, setHighlightKind] = useState<'topCities' | 'topProvinces' | 'topMunicipalities' | 'topPerCapita'>('topCities');

  const stats = useMemo(() => {
    const byYear = overview.nationalByYear;
    const y2002 = byYear.find((y) => y.year === 2002);
    const y2025 = byYear.find((y) => y.year === 2025) ?? byYear[byYear.length - 1];
    const span = y2002 && y2025 ? Math.max(1, y2025.year - y2002.year) : 23;
    const assetsCagr =
      y2002 && y2025 && y2002.all.assets > 0
        ? (Math.pow(y2025.all.assets / y2002.all.assets, 1 / span) - 1) * 100
        : null;
    const revCagr =
      y2002 && y2025 && y2002.all.revenue > 0
        ? (Math.pow(y2025.all.revenue / y2002.all.revenue, 1 / span) - 1) * 100
        : null;

    const op2025 = overview.opinionsByYear.find((o) => o.year === 2025);
    const op2018 = overview.opinionsByYear.find((o) => o.year === 2018);
    const unmod25 = op2025 && op2025.total > 0 ? (op2025.Unmodified / op2025.total) * 100 : null;
    const unmod18 = op2018 && op2018.total > 0 ? (op2018.Unmodified / op2018.total) * 100 : null;

    return {
      y2025,
      y2002,
      assetsCagr,
      revCagr,
      op2025,
      unmod25,
      unmod18,
    };
  }, [overview]);

  const trendSeries = useMemo(() => {
    return overview.nationalByYear
      .filter((n: NationalYearSummary) => (tier === 'barangay' ? n.year >= 2010 : true))
      .map((n: NationalYearSummary) => {
        const src = n[tier];
        return {
          year: String(n.year),
          std: n.std,
          Assets: Number((src.assets / 1e12).toFixed(3)),
          Liabilities: Number((src.liabilities / 1e12).toFixed(3)),
          Equity: Number((src.equity / 1e12).toFixed(3)),
          Revenue: Number((src.revenue / 1e9).toFixed(2)),
          Expenses: Number((src.expenses / 1e9).toFixed(2)),
          Surplus: Number((src.surplus / 1e9).toFixed(2)),
          lguCount: tier === 'barangay' ? n.barangay.totalBrgys : n[tier].lguCount,
        };
      });
  }, [overview.nationalByYear, tier]);

  const regionalBars = useMemo(() => {
    return overview.regionsMeta
      .slice()
      .sort((a, b) => b.latestAssets - a.latestAssets)
      .map((r) => ({
        code: r.code,
        name: r.shortName,
        Assets: Number((r.latestAssets / 1e9).toFixed(1)),
        Revenue: Number((r.latestRevenue / 1e9).toFixed(1)),
        unmodRate: r.unmodifiedRate2025,
      }));
  }, [overview.regionsMeta]);

  const opinionSeries = useMemo(() => {
    return overview.opinionsByYear
      .filter((o) => o.year >= 2018)
      .map((o) => ({
        year: String(o.year),
        Unmodified: o.Unmodified,
        Qualified: o.Qualified,
        Adverse: o.Adverse,
        Disclaimer: o.Disclaimer,
        'Not Audited': o['Not Audited'],
      }));
  }, [overview.opinionsByYear]);

  const highlightRows = overview.highlights[highlightKind] ?? [];

  return (
    <div>
      {/* Accounting Standards Coverage Notice */}
      <div className="ed-scope-banner">
        <Info size={16} color="#0b4fd9" style={{ flexShrink: 0, marginTop: 2 }} />
        <div>
          <strong>24-Year Longitudinal Normalization (CY 2002–2025):</strong> Reconstructs Philippine LGU financial statements across
          <strong> NGAS</strong> (2002–2014, incl. granular BS/I&amp;E/CF line items in 2002–2007),{' '}
          <strong>PPSAS</strong> (2015–2019), and <strong>IPSAS</strong> (2020–2025), harmonizing exact vs. thousand-peso scales,
          boundary changes (<code>NIR</code>, <code>BARMM</code>, <code>R04</code>), and <strong>PSA PSGC Q2 2024</strong> demographics.
        </div>
      </div>

      {/* National KPI Strip */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-header">
            <span>FY 2025 Combined LGU Assets</span>
            <Landmark size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(stats.y2025?.all.assets)}</div>
          <div className="kpi-sub">
            {stats.assetsCagr !== null && (
              <span className="delta-up">+{stats.assetsCagr.toFixed(1)}% CAGR (02–25)</span>
            )}
            <span>· From {fmtPhpCompact(stats.y2002?.all.assets)} in 2002</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>FY 2025 Annual Revenue</span>
            <TrendingUp size={15} color="#4a6b5a" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(stats.y2025?.all.revenue)}</div>
          <div className="kpi-sub">
            {stats.revCagr !== null && (
              <span className="delta-up">+{stats.revCagr.toFixed(1)}% CAGR</span>
            )}
            <span>· Expenses {fmtPhpCompact(stats.y2025?.all.expenses)}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>FY 2025 Entities Covered</span>
            <Building2 size={15} color="#08286e" />
          </div>
          <div className="kpi-value">{fmtInt(stats.y2025?.all.lguCount)}</div>
          <div className="kpi-sub">
            <span>{stats.y2025?.province.lguCount} Prov · {stats.y2025?.city.lguCount} Cities · {fmtInt(stats.y2025?.municipality.lguCount)} Mun</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>FY 2025 Unmodified Audits</span>
            <CheckCircle2 size={15} color="#006939" />
          </div>
          <div className="kpi-value">{fmtInt(stats.op2025?.Unmodified)}</div>
          <div className="kpi-sub">
            {stats.unmod25 !== null && (
              <span className="delta-up">{fmtPct(stats.unmod25)} clean</span>
            )}
            <span>(up from {fmtPct(stats.unmod18)} in 2018)</span>
          </div>
        </div>
      </div>

      {/* Tier Switcher Bar for National Charts */}
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">24-Year National LGU Financial Trajectory (CY 2002–2025)</h2>
            <p className="card-subtitle">
              Track combined balance sheets and annual cash flows across accounting transitions (NGAS → PPSAS → IPSAS).
            </p>
          </div>
          <div className="pill-group" role="group" aria-label="Filter tier">
            {(['all', 'province', 'city', 'municipality', 'barangay'] as TierFilter[]).map((t) => (
              <button
                key={t}
                type="button"
                className={`pill-btn ${tier === t ? 'active' : ''}`}
                onClick={() => setTier(t)}
              >
                {t === 'all' ? 'All Tiers' : t === 'barangay' ? 'Barangays (10–25)' : `${fmtTierLabel(t)}s`}
              </button>
            ))}
          </div>
        </div>

        <div className="card-body">
          <div className="grid-2" style={{ marginBottom: 0 }}>
            <div>
              <div className="eyebrow" style={{ marginBottom: 8 }}>
                Statement of Financial Position (₱ Trillions)
              </div>
              <div style={{ width: '100%', height: 310 }}>
                <ResponsiveContainer>
                  <AreaChart data={trendSeries} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" />
                    <XAxis dataKey="year" tick={{ fontSize: 11, fill: '#2b3a55' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#2b3a55' }} tickFormatter={(v) => `₱${v}T`} />
                    <Tooltip
                      formatter={(val: unknown, name: unknown) => [`₱${Number(val).toFixed(3)}T`, String(name)]}
                      contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <ReferenceLine x="2015" stroke="#4a6b5a" strokeDasharray="4 4" label={{ value: 'PPSAS', position: 'top', fontSize: 10, fill: '#4a6b5a' }} />
                    <ReferenceLine x="2020" stroke="#08286e" strokeDasharray="4 4" label={{ value: 'IPSAS', position: 'top', fontSize: 10, fill: '#08286e' }} />
                    <Area type="monotone" dataKey="Assets" stroke="#0b4fd9" fill="#e8efff" strokeWidth={2} />
                    <Area type="monotone" dataKey="Equity" stroke="#4a6b5a" fill="#edf3f0" strokeWidth={2} />
                    <Area type="monotone" dataKey="Liabilities" stroke="#b8893a" fill="#fbf6ec" strokeWidth={1.7} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div>
              <div className="eyebrow" style={{ marginBottom: 8 }}>
                Revenue, Expenses &amp; Net Surplus/Deficit (₱ Billions)
              </div>
              <div style={{ width: '100%', height: 310 }}>
                <ResponsiveContainer>
                  <ComposedChart data={trendSeries} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" />
                    <XAxis dataKey="year" tick={{ fontSize: 11, fill: '#2b3a55' }} />
                    <YAxis tick={{ fontSize: 11, fill: '#2b3a55' }} tickFormatter={(v) => `₱${v}B`} />
                    <Tooltip
                      formatter={(val: unknown, name: unknown) => [`₱${Number(val).toFixed(1)}B`, String(name)]}
                      contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="Revenue" fill="#0b4fd9" />
                    <Bar dataKey="Expenses" fill="#9fb2cc" />
                    <Line type="monotone" dataKey="Surplus" stroke="#006939" strokeWidth={2.2} dot={{ r: 2 }} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Regional Footprint + Audit Opinion Trends */}
      <div className="grid-2">
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Regional Wealth &amp; Revenue Distribution (FY 2025)</h3>
              <p className="card-subtitle">Click any region bar to inspect its 24-year province &amp; LGU breakdown.</p>
            </div>
            <button type="button" className="btn" onClick={() => onJumpTab('regions')}>
              All 18 Regions <ArrowRight size={14} />
            </button>
          </div>
          <div className="card-body">
            <div style={{ width: '100%', height: 420 }}>
              <ResponsiveContainer>
                <BarChart
                  data={regionalBars}
                  layout="vertical"
                  margin={{ top: 4, right: 20, left: 26, bottom: 4 }}
                  onClick={(st) => {
                    const idx = st?.activeTooltipIndex;
                    if (typeof idx === 'number' && regionalBars[idx]) {
                      onOpenRegion(regionalBars[idx].code);
                    }
                  }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" horizontal={false} />
                  <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => `₱${v}B`} />
                  <YAxis type="category" dataKey="name" width={88} tick={{ fontSize: 11, fill: '#0c1b33' }} />
                  <Tooltip
                    formatter={(val: unknown, name: unknown) => [`₱${Number(val).toFixed(1)}B`, String(name)]}
                    contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="Assets" fill="#0b4fd9" cursor="pointer" />
                  <Bar dataKey="Revenue" fill="#4a6b5a" cursor="pointer" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">COA Audit Opinion Trajectory (2018–2025)</h3>
              <p className="card-subtitle">Clean (Unmodified) opinions have more than doubled since CY 2018.</p>
            </div>
            <button type="button" className="btn" onClick={() => onJumpTab('opinions')}>
              Audit Explorer <ArrowRight size={14} />
            </button>
          </div>
          <div className="card-body">
            <div style={{ width: '100%', height: 420 }}>
              <ResponsiveContainer>
                <BarChart data={opinionSeries} margin={{ top: 10, right: 12, left: 0, bottom: 4 }}>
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
      </div>

      {/* Top LGUs Leaderboard (Understanding Local Scale & Per-Capita Strength) */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">FY 2025 Local Government Leaders</h3>
            <p className="card-subtitle">Click any locality to open its 24-year reconstructed financial statements and charts.</p>
          </div>
          <div className="pill-group">
            {[
              { id: 'topCities', label: 'Top Cities' },
              { id: 'topProvinces', label: 'Top Provinces' },
              { id: 'topMunicipalities', label: 'Top Municipalities' },
              { id: 'topPerCapita', label: 'Top Assets / Capita' },
            ].map((item) => (
              <button
                key={item.id}
                type="button"
                className={`pill-btn ${highlightKind === item.id ? 'active' : ''}`}
                onClick={() => setHighlightKind(item.id as typeof highlightKind)}
              >
                {item.label}
              </button>
            ))}
          </div>
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>#</th>
                <th>Locality</th>
                <th>Tier / Class</th>
                <th>Region</th>
                <th className="num">2024 Pop.</th>
                <th className="num">Total Assets</th>
                <th className="num">{highlightKind === 'topPerCapita' ? 'Assets / Capita' : 'Annual Revenue'}</th>
                <th>{highlightKind === 'topPerCapita' ? 'Revenue / Capita' : 'Audit Opinion'}</th>
              </tr>
            </thead>
            <tbody>
              {highlightRows.map((row, idx) => (
                <tr key={row.slug} className="clickable" onClick={() => onOpenLgu(row.slug)}>
                  <td className="mono" style={{ width: 42 }}>{idx + 1}</td>
                  <td>
                    <div className="cell-primary">{row.name}</div>
                    <div className="cell-secondary">{row.province || 'Independent / Provincial'}</div>
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
                      <span className={tierBadgeClass(row.type)}>{fmtTierLabel(row.type)}</span>
                      {row.cityClass && <span className="badge badge-other">{row.cityClass}</span>}
                      {row.incomeClass && <span className="badge badge-other">{row.incomeClass}</span>}
                    </div>
                  </td>
                  <td className="mono">{row.region}</td>
                  <td className="num">{fmtInt(row.pop)}</td>
                  <td className="num" style={{ fontWeight: 600, color: 'var(--ed-ink)' }}>{fmtPhpCompact(row.assets)}</td>
                  <td className="num">
                    {highlightKind === 'topPerCapita'
                      ? fmtPhpCompact(row.assetsPerCapita)
                      : fmtPhpCompact(row.revenue)}
                  </td>
                  <td>
                    {highlightKind === 'topPerCapita' ? (
                      <span className="num">{fmtPhpCompact(row.revenuePerCapita)} / res</span>
                    ) : (
                      <span className={opinionBadgeClass(row.opinion)}>{row.opinion ?? '—'}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="pagination">
          <span>Showing Top 10 of {fmtInt(overview.entityCount)} unified LGU entities</span>
          <button type="button" className="btn" onClick={() => onJumpTab('directory')}>
            <Users size={14} /> Browse Full LGU Directory
          </button>
        </div>
      </div>

      {/* 24-Year Directory Grid */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Browse All 24 Fiscal Years (CY 2002–2025)</h3>
            <p className="card-subtitle">Click any calendar year to inspect that year&rsquo;s nationwide financial table.</p>
          </div>
        </div>
        <div className="ed-year-grid">
          {overview.nationalByYear
            .slice()
            .reverse()
            .map((yr) => (
              <button
                key={yr.year}
                type="button"
                className="ed-year-card"
                onClick={() => onOpenYear(yr.year)}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span className="ed-year-card-cy">CY {yr.year}</span>
                  <span className="badge badge-other">{yr.std}</span>
                </div>
                <div className="ed-year-card-total">{fmtPhpCompact(yr.all.assets)}</div>
                <div className="ed-year-card-meta">
                  <span>{fmtInt(yr.all.lguCount)} LGUs</span>
                  <span>Rev {fmtPhpCompact(yr.all.revenue)}</span>
                </div>
              </button>
            ))}
        </div>
      </div>
    </div>
  );
}

import { useEffect, useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ArrowLeft, MapPin } from 'lucide-react';
import type { OverviewData, RegionBundle } from '../types';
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
  activeRegionCode?: string;
  loadRegion: (code: string) => Promise<RegionBundle | null>;
  onSelectRegion: (code: string) => void;
  onBackToRegions: () => void;
  onOpenLgu: (slug: string) => void;
}

const REGION_COMPARE_COLORS = ['#0b4fd9', '#006939', '#b8893a', '#c8102e', '#6d28d9'];

export function RegionsTab({
  overview,
  activeRegionCode,
  loadRegion,
  onSelectRegion,
  onBackToRegions,
  onOpenLgu,
}: Props) {
  const [regionBundle, setRegionBundle] = useState<RegionBundle | null>(null);
  const [loading, setLoading] = useState(false);
  const [tierFilter, setTierFilter] = useState<'all' | 'province' | 'city' | 'municipality'>('all');
  const [compareCodes, setCompareCodes] = useState<string[]>(['NCR', 'R04A', 'R03', 'R07', 'R11']);

  useEffect(() => {
    if (!activeRegionCode) {
      setRegionBundle(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    loadRegion(activeRegionCode).then((rb) => {
      if (!cancelled) {
        setRegionBundle(rb);
        setLoading(false);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [activeRegionCode, loadRegion]);

  const compareSeries = useMemo(() => {
    return overview.years.map((fy) => {
      const row: Record<string, string | number> = { year: String(fy) };
      for (const code of compareCodes) {
        const pt = (overview.regionalByYear[code] ?? []).find((x) => x.year === fy);
        row[code] = pt ? Number((pt.assets / 1e9).toFixed(2)) : 0;
      }
      return row;
    });
  }, [overview.years, overview.regionalByYear, compareCodes]);

  const toggleCompare = (code: string) => {
    setCompareCodes((prev) => {
      if (prev.includes(code)) {
        return prev.length > 1 ? prev.filter((c) => c !== code) : prev;
      }
      return [...prev.slice(-4), code];
    });
  };

  if (activeRegionCode) {
    if (loading || !regionBundle) {
      return (
        <div className="card">
          <div className="card-body">Loading {activeRegionCode} 24-year regional dataset...</div>
        </div>
      );
    }

    const { region, byYear, byTierYear, lgus } = regionBundle;
    const allLgus = Object.values(lgus)
      .filter((d) => tierFilter === 'all' || d.meta.type === tierFilter)
      .map((d) => {
        const last = [...d.financials].reverse().find((f) => f.submitted === 1) ?? d.financials[d.financials.length - 1];
        const lastOp = d.opinions.length > 0 ? d.opinions[d.opinions.length - 1] : null;
        return { meta: d.meta, last, lastOp, years: d.financials.length };
      })
      .sort((a, b) => (b.last?.assets ?? -1) - (a.last?.assets ?? -1));

    const chartData = byYear.map((pt) => {
      const provPt = (byTierYear.province ?? []).find((x) => x.year === pt.year);
      const cityPt = (byTierYear.city ?? []).find((x) => x.year === pt.year);
      const munPt = (byTierYear.municipality ?? []).find((x) => x.year === pt.year);
      return {
        year: String(pt.year),
        Provinces: Number(((provPt?.assets ?? 0) / 1e9).toFixed(2)),
        Cities: Number(((cityPt?.assets ?? 0) / 1e9).toFixed(2)),
        Municipalities: Number(((munPt?.assets ?? 0) / 1e9).toFixed(2)),
        Revenue: Number((pt.revenue / 1e9).toFixed(2)),
        Expenses: Number((pt.expenses / 1e9).toFixed(2)),
      };
    });

    return (
      <div>
        <div style={{ marginBottom: 16 }}>
          <button type="button" className="btn" onClick={onBackToRegions}>
            <ArrowLeft size={14} /> All 18 Regions
          </button>
        </div>

        <div className="ed-masthead" style={{ marginBottom: 24 }}>
          <div className="ed-masthead-inner" style={{ padding: '26px 28px' }}>
            <div className="ed-masthead-meta" style={{ marginBottom: 12, paddingBottom: 10 }}>
              <span>{region.code} · {region.islandGroup}</span>
              <span>{fmtInt(region.latestLguCount)} Reporting LGUs in FY 2025</span>
            </div>
            <h1 className="ed-masthead-title" style={{ fontSize: 'clamp(22px, 3vw, 32px)' }}>
              {region.name}
            </h1>
            <p className="ed-masthead-lede" style={{ fontSize: 14, marginTop: 6 }}>
              FY 2025 Combined Assets: <strong>{fmtPhpCompact(region.latestAssets)}</strong> ·
              Annual Revenue: <strong>{fmtPhpCompact(region.latestRevenue)}</strong> ·
              Clean Audit Rate: <strong>{fmtPct(region.unmodifiedRate2025)}</strong>
            </p>
          </div>
        </div>

        <div className="grid-2">
          <div className="card">
            <div className="card-header">
              <h3 className="card-title">{region.shortName} Assets by LGU Tier (2002–2025, ₱B)</h3>
            </div>
            <div className="card-body">
              <div style={{ width: '100%', height: 280 }}>
                <ResponsiveContainer>
                  <AreaChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" />
                    <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₱${v}B`} />
                    <Tooltip contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Area type="monotone" dataKey="Cities" stackId="1" stroke="#b8893a" fill="#fbf6ec" />
                    <Area type="monotone" dataKey="Provinces" stackId="1" stroke="#0b4fd9" fill="#e8efff" />
                    <Area type="monotone" dataKey="Municipalities" stackId="1" stroke="#4a6b5a" fill="#edf3f0" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <h3 className="card-title">{region.shortName} Revenue vs. Expenses (2002–2025, ₱B)</h3>
            </div>
            <div className="card-body">
              <div style={{ width: '100%', height: 280 }}>
                <ResponsiveContainer>
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" />
                    <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₱${v}B`} />
                    <Tooltip contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="Revenue" fill="#0b4fd9" />
                    <Bar dataKey="Expenses" fill="#9fb2cc" />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">All Localities in {region.shortName} ({fmtInt(allLgus.length)})</h3>
              <p className="card-subtitle">Click any LGU to view its reconstructed 24-year financial statements.</p>
            </div>
            <div className="pill-group">
              {(['all', 'province', 'city', 'municipality'] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  className={`pill-btn ${tierFilter === t ? 'active' : ''}`}
                  onClick={() => setTierFilter(t)}
                >
                  {t === 'all' ? 'All Tiers' : `${fmtTierLabel(t)}s`}
                </button>
              ))}
            </div>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Locality</th>
                  <th>Tier / Class</th>
                  <th className="num">2024 Pop.</th>
                  <th className="num">Latest Assets</th>
                  <th className="num">Revenue</th>
                  <th className="num">Surplus</th>
                  <th className="num">Yrs</th>
                  <th>Latest Opinion</th>
                </tr>
              </thead>
              <tbody>
                {allLgus.map(({ meta, last, lastOp, years }) => (
                  <tr key={meta.slug} className="clickable" onClick={() => onOpenLgu(meta.slug)}>
                    <td>
                      <div className="cell-primary">{meta.name}</div>
                      <div className="cell-secondary">{meta.province || 'Provincial / Independent'}</div>
                    </td>
                    <td>
                      <span className={tierBadgeClass(meta.type)}>{fmtTierLabel(meta.type)}</span>{' '}
                      {meta.incomeClass && <span className="badge badge-other">{meta.incomeClass}</span>}
                    </td>
                    <td className="num">{fmtInt(meta.pop2024 ?? meta.pop2020)}</td>
                    <td className="num" style={{ fontWeight: 600 }}>{fmtPhpCompact(last?.assets)}</td>
                    <td className="num">{fmtPhpCompact(last?.revenue)}</td>
                    <td className="num">{fmtPhpCompact(last?.surplus)}</td>
                    <td className="num">{years}</td>
                    <td>{lastOp ? <span className={opinionBadgeClass(lastOp.opinion)}>{lastOp.opinion}</span> : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Cross-Region 24-Year Asset Growth Comparison (2002–2025, ₱ Billions)</h2>
            <p className="card-subtitle">Toggle up to 5 regions below using canonical boundary assignments (`NIR` and `BARMM` normalized backwards).</p>
          </div>
        </div>
        <div className="toolbar" style={{ gap: 6 }}>
          {overview.regionsMeta.map((r) => {
            const active = compareCodes.includes(r.code);
            return (
              <button
                key={r.code}
                type="button"
                className={`ed-subyear-btn ${active ? 'active' : ''}`}
                onClick={() => toggleCompare(r.code)}
              >
                {r.code}
              </button>
            );
          })}
        </div>
        <div className="card-body">
          <div style={{ width: '100%', height: 320 }}>
            <ResponsiveContainer>
              <LineChart data={compareSeries} margin={{ top: 8, right: 14, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" />
                <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₱${v}B`} />
                <Tooltip
                  formatter={(val: unknown, name: unknown) => [`₱${fmtInt(Number(val))}B`, String(name)]}
                  contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }}
                />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                {compareCodes.map((code, i) => (
                  <Line
                    key={code}
                    type="monotone"
                    dataKey={code}
                    stroke={REGION_COMPARE_COLORS[i % REGION_COMPARE_COLORS.length]}
                    strokeWidth={2.2}
                    dot={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">All 18 Philippine Regions (FY 2025 Summary)</h2>
            <p className="card-subtitle">Click any region row to view its 24-year tier breakdown and complete list of provinces, cities, and municipalities.</p>
          </div>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Region</th>
                <th>Island Group</th>
                <th className="num">LGUs (2025)</th>
                <th className="num">FY 2025 Assets</th>
                <th className="num">FY 2025 Equity</th>
                <th className="num">FY 2025 Revenue</th>
                <th className="num">Unmodified Rate</th>
              </tr>
            </thead>
            <tbody>
              {overview.regionsMeta.map((r) => (
                <tr key={r.code} className="clickable" onClick={() => onSelectRegion(r.code)}>
                  <td>
                    <div className="cell-primary" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <MapPin size={14} color="#0b4fd9" />
                      {r.name}
                    </div>
                    <div className="cell-secondary mono">{r.code}</div>
                  </td>
                  <td>{r.islandGroup}</td>
                  <td className="num">{fmtInt(r.latestLguCount)}</td>
                  <td className="num" style={{ fontWeight: 600 }}>{fmtPhpCompact(r.latestAssets)}</td>
                  <td className="num">{fmtPhpCompact(r.latestEquity)}</td>
                  <td className="num">{fmtPhpCompact(r.latestRevenue)}</td>
                  <td className="num">
                    <span className={r.unmodifiedRate2025 >= 25 ? 'delta-up' : ''}>{fmtPct(r.unmodifiedRate2025)}</span>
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

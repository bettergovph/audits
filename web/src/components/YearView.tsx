import { useEffect, useMemo, useState } from 'react';
import { Search } from 'lucide-react';
import type { OverviewData, YearBundle } from '../types';
import {
  fmtInt,
  fmtPct,
  fmtPhpCompact,
  fmtTierLabel,
  opinionBadgeClass,
  tierBadgeClass,
} from '../utils/format';

interface Props {
  year: number;
  overview: OverviewData;
  loadYear: (year: number) => Promise<YearBundle | null>;
  onSelectYear: (year: number) => void;
  onOpenLgu: (slug: string, fy?: number) => void;
}

export function YearView({ year, overview, loadYear, onSelectYear, onOpenLgu }: Props) {
  const [bundle, setBundle] = useState<YearBundle | null>(null);
  const [loading, setLoading] = useState(true);
  const [subTab, setSubTab] = useState<'lgus' | 'barangays'>('lgus');
  const [tier, setTier] = useState('all');
  const [region, setRegion] = useState('all');
  const [q, setQ] = useState('');
  const [page, setPage] = useState(0);
  const pageSize = 50;

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setPage(0);
    loadYear(year).then((yb) => {
      if (!cancelled) {
        setBundle(yb);
        setLoading(false);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [year, loadYear]);

  const filteredLgus = useMemo(() => {
    if (!bundle) return [];
    const ql = q.trim().toLowerCase();
    return bundle.lgus.filter((row) => {
      if (tier !== 'all' && row.type !== tier) return false;
      if (region !== 'all' && row.region !== region) return false;
      if (ql) {
        const hay = `${row.name} ${row.province} ${row.region}`.toLowerCase();
        if (!hay.includes(ql)) return false;
      }
      return true;
    });
  }, [bundle, tier, region, q]);

  const filteredBrgys = useMemo(() => {
    if (!bundle) return [];
    const ql = q.trim().toLowerCase();
    return bundle.barangays.filter((row) => {
      if (region !== 'all' && row.region !== region) return false;
      if (ql) {
        const hay = `${row.rawName} ${row.province} ${row.region}`.toLowerCase();
        if (!hay.includes(ql)) return false;
      }
      return true;
    });
  }, [bundle, region, q]);

  const activeList = subTab === 'lgus' ? filteredLgus : filteredBrgys;
  const totalPages = Math.max(1, Math.ceil(activeList.length / pageSize));
  const sliceLgus = filteredLgus.slice(page * pageSize, (page + 1) * pageSize);
  const sliceBrgys = filteredBrgys.slice(page * pageSize, (page + 1) * pageSize);

  return (
    <div>
      {/* Year Switcher Subbar */}
      <div className="ed-year-subbar">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, flexWrap: 'wrap', gap: 10 }}>
          <div className="eyebrow">Calendar Year Snapshot ({year})</div>
          {bundle && (
            <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              <span className="badge badge-wd">{bundle.summary.std}</span>
              <span style={{ fontSize: 12, color: 'var(--ed-ink-2)' }}>
                {fmtInt(bundle.summary.all.lguCount)} LGU records · {fmtInt(bundle.barangays.length)} Barangay city/mun aggregates
              </span>
            </div>
          )}
        </div>
        <div className="ed-year-subbar-buttons">
          {overview.years.map((y) => (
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
      </div>

      {loading || !bundle ? (
        <div className="card"><div className="card-body">Loading CY {year} report tables...</div></div>
      ) : (
        <>
          <div className="kpi-grid">
            <div className="kpi-card">
              <div className="kpi-header"><span>Total Assets ({year})</span></div>
              <div className="kpi-value">{fmtPhpCompact(bundle.summary.all.assets)}</div>
              <div className="kpi-sub"><span>Equity: {fmtPhpCompact(bundle.summary.all.equity)}</span></div>
            </div>
            <div className="kpi-card">
              <div className="kpi-header"><span>Total Revenue ({year})</span></div>
              <div className="kpi-value">{fmtPhpCompact(bundle.summary.all.revenue)}</div>
              <div className="kpi-sub"><span>Expenses: {fmtPhpCompact(bundle.summary.all.expenses)}</span></div>
            </div>
            <div className="kpi-card">
              <div className="kpi-header"><span>Net Surplus / Income</span></div>
              <div className="kpi-value">{fmtPhpCompact(bundle.summary.all.surplus)}</div>
              <div className="kpi-sub"><span>Standard: {bundle.summary.std}</span></div>
            </div>
            <div className="kpi-card">
              <div className="kpi-header"><span>Barangays Aggregate ({year})</span></div>
              <div className="kpi-value">{fmtPhpCompact(bundle.summary.barangay.assets)}</div>
              <div className="kpi-sub">
                <span>{bundle.summary.barangay.totalBrgys > 0 ? `${fmtInt(bundle.summary.barangay.withFs)} / ${fmtInt(bundle.summary.barangay.totalBrgys)} brgys` : 'Not in COA Part III prior to 2010'}</span>
              </div>
            </div>
          </div>

          <div className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">CY {year} Consolidated Table</h2>
                <p className="card-subtitle">Click any locality row to open its full reconstructed financial statements for CY {year}.</p>
              </div>
              <div className="pill-group">
                <button
                  type="button"
                  className={`pill-btn ${subTab === 'lgus' ? 'active' : ''}`}
                  onClick={() => { setSubTab('lgus'); setPage(0); }}
                >
                  Provinces, Cities &amp; Mun ({fmtInt(bundle.lgus.length)})
                </button>
                <button
                  type="button"
                  className={`pill-btn ${subTab === 'barangays' ? 'active' : ''}`}
                  disabled={bundle.barangays.length === 0}
                  onClick={() => { setSubTab('barangays'); setPage(0); }}
                >
                  Barangay Aggregates ({fmtInt(bundle.barangays.length)})
                </button>
              </div>
            </div>

            <div className="toolbar">
              <div className="search-box">
                <Search size={15} />
                <input
                  type="text"
                  value={q}
                  placeholder="Filter by LGU or province..."
                  onChange={(e) => { setQ(e.target.value); setPage(0); }}
                />
              </div>
              {subTab === 'lgus' && (
                <select className="filter-select" value={tier} onChange={(e) => { setTier(e.target.value); setPage(0); }}>
                  <option value="all">All LGU Tiers</option>
                  <option value="province">Provinces</option>
                  <option value="city">Cities</option>
                  <option value="municipality">Municipalities</option>
                </select>
              )}
              <select className="filter-select" value={region} onChange={(e) => { setRegion(e.target.value); setPage(0); }}>
                <option value="all">All 18 Regions</option>
                {overview.regionsMeta.map((r) => (
                  <option key={r.code} value={r.code}>{r.shortName}</option>
                ))}
              </select>
            </div>

            <div className="table-wrap">
              {subTab === 'lgus' ? (
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Locality</th>
                      <th>Tier</th>
                      <th>Region</th>
                      <th className="num">Assets</th>
                      <th className="num">Liabilities</th>
                      <th className="num">Equity</th>
                      <th className="num">Revenue</th>
                      <th className="num">Expenses</th>
                      <th className="num">Surplus</th>
                      <th>Opinion</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sliceLgus.map((r) => (
                      <tr key={r.slug} className="clickable" onClick={() => onOpenLgu(r.slug, year)}>
                        <td>
                          <div className="cell-primary">{r.name}</div>
                          <div className="cell-secondary">{r.province || 'Provincial / Independent'}</div>
                        </td>
                        <td><span className={tierBadgeClass(r.type)}>{fmtTierLabel(r.type)}</span></td>
                        <td className="mono">{r.region}</td>
                        <td className="num" style={{ fontWeight: 600 }}>{r.submitted ? fmtPhpCompact(r.assets) : 'Unsubmitted'}</td>
                        <td className="num">{fmtPhpCompact(r.liabilities)}</td>
                        <td className="num">{fmtPhpCompact(r.equity)}</td>
                        <td className="num">{fmtPhpCompact(r.revenue)}</td>
                        <td className="num">{fmtPhpCompact(r.expenses)}</td>
                        <td className="num">{fmtPhpCompact(r.surplus)}</td>
                        <td>{r.opinion ? <span className={opinionBadgeClass(r.opinion)}>{r.opinion}</span> : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : (
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Parent City / Municipality</th>
                      <th>Region</th>
                      <th className="num">Total Brgys</th>
                      <th className="num">With FS</th>
                      <th className="num">Sub %</th>
                      <th className="num">Brgy Assets</th>
                      <th className="num">Brgy Revenue</th>
                      <th className="num">Brgy Expenses</th>
                      <th className="num">Brgy Surplus</th>
                    </tr>
                  </thead>
                  <tbody>
                    {sliceBrgys.map((b, i) => (
                      <tr
                        key={`${b.region}-${b.province}-${b.rawName}-${i}`}
                        className={b.parentSlug ? 'clickable' : ''}
                        onClick={() => b.parentSlug && onOpenLgu(b.parentSlug, year)}
                      >
                        <td>
                          <div className="cell-primary">{b.rawName}</div>
                          <div className="cell-secondary">{b.province || 'NCR / Independent City'}</div>
                        </td>
                        <td className="mono">{b.region}</td>
                        <td className="num">{fmtInt(b.totalBrgys)}</td>
                        <td className="num">{fmtInt(b.withFs)}</td>
                        <td className="num">{fmtPct(b.subRate)}</td>
                        <td className="num" style={{ fontWeight: 600 }}>{fmtPhpCompact(b.assets)}</td>
                        <td className="num">{fmtPhpCompact(b.revenue)}</td>
                        <td className="num">{fmtPhpCompact(b.expenses)}</td>
                        <td className="num">{fmtPhpCompact(b.surplus)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>

            <div className="pagination">
              <span>
                Showing {fmtInt(page * pageSize + 1)}–{fmtInt(Math.min(activeList.length, (page + 1) * pageSize))} of {fmtInt(activeList.length)}
              </span>
              <div style={{ display: 'flex', gap: 6 }}>
                <button type="button" className="btn" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>Previous</button>
                <span style={{ alignSelf: 'center', padding: '0 8px' }}>Page {page + 1} / {totalPages}</span>
                <button type="button" className="btn" disabled={page + 1 >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</button>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

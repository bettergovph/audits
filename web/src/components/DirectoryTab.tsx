import { useMemo, useState } from 'react';
import { ArrowDownUp, Download, Search } from 'lucide-react';
import type { DirectoryEntry, OverviewData } from '../types';
import {
  downloadCsv,
  fmtInt,
  fmtPhpCompact,
  fmtTierLabel,
  opinionBadgeClass,
  tierBadgeClass,
} from '../utils/format';

interface Props {
  directory: DirectoryEntry[];
  overview: OverviewData;
  onOpenLgu: (slug: string) => void;
}

type SortKey = 'name' | 'pop' | 'latestAssets' | 'assetsPc' | 'latestRevenue' | 'assetsCagr' | 'yearsCount';

export function DirectoryTab({ directory, overview, onOpenLgu }: Props) {
  const [search, setSearch] = useState('');
  const [tier, setTier] = useState<string>('all');
  const [region, setRegion] = useState<string>('all');
  const [opinion, setOpinion] = useState<string>('all');
  const [sortKey, setSortKey] = useState<SortKey>('latestAssets');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const [page, setPage] = useState(0);
  const pageSize = 50;

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = directory.filter((d) => {
      if (tier !== 'all' && d.type !== tier) return false;
      if (region !== 'all' && d.region !== region) return false;
      if (opinion !== 'all' && (d.latestOpinion ?? 'None') !== opinion) return false;
      if (q) {
        const hay = `${d.name} ${d.province} ${d.region} ${d.psgc ?? ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const getVal = (d: DirectoryEntry): number | string => {
      switch (sortKey) {
        case 'name':
          return d.name;
        case 'pop':
          return d.pop ?? -1;
        case 'latestAssets':
          return d.latestAssets ?? -1;
        case 'assetsPc':
          return d.pop && d.pop > 0 && d.latestAssets ? d.latestAssets / d.pop : -1;
        case 'latestRevenue':
          return d.latestRevenue ?? -1;
        case 'assetsCagr':
          return d.assetsCagr ?? -999;
        case 'yearsCount':
          return d.yearsCount;
      }
    };

    list.sort((a, b) => {
      const av = getVal(a);
      const bv = getVal(b);
      if (typeof av === 'string' && typeof bv === 'string') {
        return sortDir === 'asc' ? av.localeCompare(bv) : bv.localeCompare(av);
      }
      return sortDir === 'asc' ? Number(av) - Number(bv) : Number(bv) - Number(av);
    });
    return list;
  }, [directory, search, tier, region, opinion, sortKey, sortDir]);

  const toggleSort = (k: SortKey) => {
    if (sortKey === k) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(k);
      setSortDir(k === 'name' ? 'asc' : 'desc');
    }
    setPage(0);
  };

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const slice = filtered.slice(page * pageSize, (page + 1) * pageSize);

  const handleExport = () => {
    downloadCsv(
      'bettergov-lgu-directory.csv',
      ['slug', 'type', 'name', 'province', 'region', 'psgc_code', 'income_class', 'city_class', 'pop_2024', 'latest_year', 'latest_assets_php', 'latest_revenue_php', 'latest_opinion', 'years_reported', 'assets_cagr_pct'],
      filtered.map((d) => [
        d.slug, d.type, d.name, d.province, d.region, d.psgc, d.incomeClass, d.cityClass,
        d.pop, d.latestYear, d.latestAssets, d.latestRevenue, d.latestOpinion, d.yearsCount, d.assetsCagr,
      ])
    );
  };

  return (
    <div className="card">
      <div className="card-header">
        <div>
          <h2 className="card-title">Philippine LGU Financial Directory ({fmtInt(directory.length)} Localities)</h2>
          <p className="card-subtitle">Filter by Province, City, Municipality, Region, or Audit Opinion. Click any row for 24-year statements &amp; charts.</p>
        </div>
        <button type="button" className="btn" onClick={handleExport}>
          <Download size={14} /> Export Filtered CSV
        </button>
      </div>

      <div className="toolbar">
        <div className="search-box">
          <Search size={15} />
          <input
            type="text"
            value={search}
            placeholder="Filter by LGU name, province, or PSGC code..."
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(0);
            }}
          />
        </div>
        <select
          className="filter-select"
          value={tier}
          onChange={(e) => {
            setTier(e.target.value);
            setPage(0);
          }}
        >
          <option value="all">All LGU Tiers</option>
          <option value="province">Provinces</option>
          <option value="city">Cities</option>
          <option value="municipality">Municipalities</option>
        </select>
        <select
          className="filter-select"
          value={region}
          onChange={(e) => {
            setRegion(e.target.value);
            setPage(0);
          }}
        >
          <option value="all">All 18 Regions</option>
          {overview.regionsMeta.map((r) => (
            <option key={r.code} value={r.code}>
              {r.shortName}
            </option>
          ))}
        </select>
        <select
          className="filter-select"
          value={opinion}
          onChange={(e) => {
            setOpinion(e.target.value);
            setPage(0);
          }}
        >
          <option value="all">All Opinions</option>
          <option value="Unmodified">Unmodified</option>
          <option value="Qualified">Qualified</option>
          <option value="Adverse">Adverse</option>
          <option value="Disclaimer">Disclaimer</option>
          <option value="Not Audited">Not Audited</option>
        </select>
      </div>

      <div className="table-wrap">
        <table className="data-table">
          <thead>
            <tr>
              <th className="sortable" onClick={() => toggleSort('name')}>
                Locality <ArrowDownUp size={11} style={{ display: 'inline', marginLeft: 3 }} />
              </th>
              <th>Tier / Class</th>
              <th>Region</th>
              <th className="num sortable" onClick={() => toggleSort('pop')}>2024 Pop.</th>
              <th className="num sortable" onClick={() => toggleSort('latestAssets')}>Latest Assets</th>
              <th className="num sortable" onClick={() => toggleSort('assetsPc')}>Assets / Res</th>
              <th className="num sortable" onClick={() => toggleSort('latestRevenue')}>Revenue</th>
              <th className="num sortable" onClick={() => toggleSort('assetsCagr')}>CAGR</th>
              <th className="num sortable" onClick={() => toggleSort('yearsCount')}>Yrs</th>
              <th>Latest Opinion</th>
            </tr>
          </thead>
          <tbody>
            {slice.map((d) => {
              const apc = d.pop && d.pop > 0 && d.latestAssets ? d.latestAssets / d.pop : null;
              return (
                <tr key={d.slug} className="clickable" onClick={() => onOpenLgu(d.slug)}>
                  <td>
                    <div className="cell-primary">{d.name}</div>
                    <div className="cell-secondary">
                      {d.province || 'Provincial / Independent'}
                      {d.psgc ? ` · ${d.psgc}` : ''}
                    </div>
                  </td>
                  <td>
                    <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
                      <span className={tierBadgeClass(d.type)}>{fmtTierLabel(d.type)}</span>
                      {d.cityClass && <span className="badge badge-other">{d.cityClass}</span>}
                      {d.incomeClass && <span className="badge badge-other">{d.incomeClass}</span>}
                    </div>
                  </td>
                  <td className="mono">{d.region}</td>
                  <td className="num">{fmtInt(d.pop)}</td>
                  <td className="num" style={{ fontWeight: 600, color: 'var(--ed-ink)' }}>
                    {fmtPhpCompact(d.latestAssets)}
                    <div style={{ fontSize: 10, fontWeight: 400, color: 'var(--ed-ink-3)' }}>CY {d.latestYear}</div>
                  </td>
                  <td className="num">{fmtPhpCompact(apc)}</td>
                  <td className="num">{fmtPhpCompact(d.latestRevenue)}</td>
                  <td className="num">
                    {d.assetsCagr !== null ? (
                      <span className={d.assetsCagr >= 0 ? 'delta-up' : 'delta-down'}>
                        {d.assetsCagr >= 0 ? '+' : ''}
                        {d.assetsCagr.toFixed(1)}%
                      </span>
                    ) : (
                      '—'
                    )}
                  </td>
                  <td className="num">{d.yearsCount}</td>
                  <td>
                    {d.latestOpinion ? (
                      <span className={opinionBadgeClass(d.latestOpinion)}>{d.latestOpinion}</span>
                    ) : (
                      '—'
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="pagination">
        <span>
          Showing {fmtInt(page * pageSize + 1)}–{fmtInt(Math.min(filtered.length, (page + 1) * pageSize))} of {fmtInt(filtered.length)} localities
        </span>
        <div style={{ display: 'flex', gap: 6 }}>
          <button type="button" className="btn" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
            Previous
          </button>
          <span style={{ alignSelf: 'center', padding: '0 8px' }}>
            Page {page + 1} / {totalPages}
          </span>
          <button type="button" className="btn" disabled={page + 1 >= totalPages} onClick={() => setPage((p) => p + 1)}>
            Next
          </button>
        </div>
      </div>
    </div>
  );
}

import { useEffect, useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  GitCompare,
  Info,
  ShieldCheck,
  Users,
  X,
} from 'lucide-react';
import type {
  DirectoryEntry,
  LguDossier,
  OverviewData,
} from '../types';
import {
  downloadCsv,
  fmtDelta,
  fmtInt,
  fmtPct,
  fmtPhpCompact,
  fmtPhpStatement,
  fmtTierLabel,
  opinionBadgeClass,
} from '../utils/format';
import { LocalitySearch } from './LocalitySearch';

interface Props {
  slug: string;
  initialYear?: number;
  overview: OverviewData;
  directory: DirectoryEntry[];
  loadLguDossier: (slug: string) => Promise<LguDossier | null>;
  onBack: () => void;
  onOpenRegion: (code: string) => void;
}

export function LocalityPage({
  slug,
  initialYear,
  overview,
  directory,
  loadLguDossier,
  onBack,
  onOpenRegion,
}: Props) {
  const [dossier, setDossier] = useState<LguDossier | null>(null);
  const [peerDossier, setPeerDossier] = useState<LguDossier | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedFy, setSelectedFy] = useState<number>(initialYear ?? 2025);
  const [selectedOpFy, setSelectedOpFy] = useState<number | null>(null);
  const [findingsScope, setFindingsScope] = useState<'year' | 'all'>('year');
  const [findingCatFilter, setFindingCatFilter] = useState<string>('all');
  const [compactNums, setCompactNums] = useState(false);
  const [chartMode, setChartMode] = useState<'total' | 'perCapita'>('total');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setFindingsScope('year');
    setFindingCatFilter('all');
    loadLguDossier(slug).then((d) => {
      if (cancelled) return;
      setDossier(d);
      setLoading(false);
      if (d && d.financials.length > 0) {
        if (initialYear && d.financials.some((f) => f.fy === initialYear)) {
          setSelectedFy(initialYear);
        } else {
          const submittedLast = [...d.financials].reverse().find((f) => f.submitted === 1);
          setSelectedFy((submittedLast ?? d.financials[d.financials.length - 1]).fy);
        }
      }
      if (d && d.opinions.length > 0) {
        if (initialYear && d.opinions.some((o) => o.fy === initialYear)) {
          setSelectedOpFy(initialYear);
        } else {
          const latestWithIssues = [...d.opinions].reverse().find((o) => (o.findings?.length ?? 0) > 0);
          const fallbackLast = d.opinions[d.opinions.length - 1];
          setSelectedOpFy((latestWithIssues ?? fallbackLast).fy);
        }
      } else {
        setSelectedOpFy(null);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [slug, initialYear, loadLguDossier]);

  const handleSelectPeer = (peerSlug: string) => {
    loadLguDossier(peerSlug).then((pd) => {
      setPeerDossier(pd);
    });
  };

  const derived = useMemo(() => {
    if (!dossier) return null;
    const { meta, financials, opinions } = dossier;
    const finByYr = new Map(financials.map((f) => [f.fy, f]));
    const peerByYr = new Map((peerDossier?.financials ?? []).map((f) => [f.fy, f]));
    const opByYr = new Map(opinions.map((o) => [o.fy, o]));

    const latestFin = [...financials].reverse().find((f) => f.submitted === 1) ?? financials[financials.length - 1];
    const firstFin = financials.find((f) => f.submitted === 1 && (f.assets ?? 0) > 0) ?? financials[0];
    const pop = meta.pop2024 ?? meta.pop2020 ?? meta.pop2015;

    const getRefPop = (fy: number, m: LguDossier['meta']) => {
      if (fy <= 2017) return m.pop2015 ?? m.pop2020 ?? m.pop2024;
      if (fy <= 2022) return m.pop2020 ?? m.pop2024 ?? m.pop2015;
      return m.pop2024 ?? m.pop2020 ?? m.pop2015;
    };

    const assetsPc = pop && pop > 0 && latestFin?.assets ? latestFin.assets / pop : null;
    const revPc = pop && pop > 0 && latestFin?.revenue ? latestFin.revenue / pop : null;
    const debtRatio =
      latestFin?.assets && latestFin.assets > 0 && latestFin.liabilities !== null
        ? (latestFin.liabilities / latestFin.assets) * 100
        : null;

    let cagr: number | null = null;
    if (firstFin && latestFin && firstFin.fy < latestFin.fy && (firstFin.assets ?? 0) > 0 && (latestFin.assets ?? 0) > 0) {
      const span = latestFin.fy - firstFin.fy;
      if (span >= 2) {
        cagr = (Math.pow(latestFin.assets! / firstFin.assets!, 1 / span) - 1) * 100;
      }
    }

    const icClean = (meta.incomeClass ?? 'All').replace(/\*$/, '').trim() || 'All';
    const bench =
      overview.peerBenchmarks[`${meta.type}:${icClean}`] ??
      overview.peerBenchmarks[`${meta.type}:All`] ??
      null;

    // Cross-year chart data (2002..2025)
    const chartSeries = financials.map((f) => {
      const refPop = getRefPop(f.fy, meta);
      const div = chartMode === 'perCapita' && refPop && refPop > 0 ? refPop : chartMode === 'total' ? 1e6 : null;
      const peerF = peerByYr.get(f.fy);
      const peerPop = peerDossier ? getRefPop(f.fy, peerDossier.meta) : null;
      const peerDiv =
        chartMode === 'perCapita' && peerPop && peerPop > 0 ? peerPop : chartMode === 'total' ? 1e6 : null;

      return {
        year: String(f.fy),
        fy: f.fy,
        Assets: f.assets !== null && div ? Number((f.assets / div).toFixed(2)) : null,
        Liabilities: f.liabilities !== null && div ? Number((f.liabilities / div).toFixed(2)) : null,
        Equity: f.equity !== null && div ? Number((f.equity / div).toFixed(2)) : null,
        Revenue: f.revenue !== null && div ? Number((f.revenue / div).toFixed(2)) : null,
        Expenses: f.expenses !== null && div ? Number((f.expenses / div).toFixed(2)) : null,
        Surplus: f.surplus !== null && div ? Number((f.surplus / div).toFixed(2)) : null,
        CashEnd: f.cashEnd !== null && div ? Number((f.cashEnd / div).toFixed(2)) : null,
        NetCf: f.netCf !== null && div ? Number((f.netCf / div).toFixed(2)) : null,
        PeerAssets: peerF && peerF.assets !== null && peerDiv ? Number((peerF.assets / peerDiv).toFixed(2)) : null,
        PeerRevenue: peerF && peerF.revenue !== null && peerDiv ? Number((peerF.revenue / peerDiv).toFixed(2)) : null,
      };
    });

    const latestOp = opinions.length > 0 ? opinions[opinions.length - 1] : null;
    const unmodCount = opinions.filter((o) => o.opinion === 'Unmodified').length;

    return {
      finByYr,
      opByYr,
      latestFin,
      firstFin,
      pop,
      assetsPc,
      revPc,
      debtRatio,
      cagr,
      bench,
      chartSeries,
      latestOp,
      unmodCount,
    };
  }, [dossier, peerDossier, chartMode, overview.peerBenchmarks]);

  const opinionsList = dossier?.opinions ?? [];
  const activeFin = derived ? (derived.finByYr.get(selectedFy) ?? derived.latestFin) : undefined;
  const prevFin = activeFin && derived ? derived.finByYr.get(activeFin.fy - 1) : undefined;
  const activeHist = activeFin && dossier ? dossier.historicalItems[String(activeFin.fy)] : undefined;
  const activeOp = activeFin && derived ? derived.opByYr.get(activeFin.fy) : undefined;
  const focusedOp =
    (selectedOpFy !== null && derived ? derived.opByYr.get(selectedOpFy) : undefined) ??
    activeOp ??
    derived?.latestOp ??
    undefined;

  const allFindings = useMemo(() => {
    const out: Array<{
      fy: number;
      opinion: LguDossier['opinions'][number]['opinion'];
      sourceFile: string;
      cat: string;
      text: string;
      amt: number | null;
      pg?: number;
      idx: number;
    }> = [];
    for (const op of [...opinionsList].reverse()) {
      (op.findings ?? []).forEach((f, i) => {
        out.push({
          fy: op.fy,
          opinion: op.opinion,
          sourceFile: op.sourceFile,
          cat: f.cat,
          text: f.text,
          amt: f.amt,
          pg: f.pg ?? op.sourcePage,
          idx: i + 1,
        });
      });
    }
    return out;
  }, [opinionsList]);

  const scopedFindings = useMemo(() => {
    if (findingsScope === 'all') return allFindings;
    if (!focusedOp) return [];
    return (focusedOp.findings ?? []).map((f, i) => ({
      fy: focusedOp.fy,
      opinion: focusedOp.opinion,
      sourceFile: focusedOp.sourceFile,
      cat: f.cat,
      text: f.text,
      amt: f.amt,
      pg: f.pg ?? focusedOp.sourcePage,
      idx: i + 1,
    }));
  }, [findingsScope, allFindings, focusedOp]);

  const availableFindingCats = useMemo(() => {
    const counts = new Map<string, number>();
    for (const f of scopedFindings) {
      counts.set(f.cat, (counts.get(f.cat) ?? 0) + 1);
    }
    return [...counts.entries()].sort((a, b) => b[1] - a[1]);
  }, [scopedFindings]);

  const visibleFindings = useMemo(() => {
    if (findingCatFilter === 'all') return scopedFindings;
    return scopedFindings.filter((f) => f.cat === findingCatFilter);
  }, [scopedFindings, findingCatFilter]);

  if (loading) {
    return (
      <div className="card">
        <div className="card-body">Loading 24-year financial dossier...</div>
      </div>
    );
  }

  if (!dossier || !derived) {
    return (
      <div className="card">
        <div className="card-body">
          <p>Locality not found.</p>
          <button type="button" className="btn" onClick={onBack}>
            <ArrowLeft size={14} /> Back
          </button>
        </div>
      </div>
    );
  }

  const { meta, financials, barangays, opinions } = dossier;
  const unitLabel = chartMode === 'perCapita' ? '₱ / Resident' : '₱ Millions';

  const handleExportCsv = () => {
    const headers = [
      'fiscal_year', 'name', 'type', 'province', 'region', 'psgc_code', 'accounting_standard',
      'submitted', 'assets_php', 'liabilities_php', 'equity_php', 'revenue_php', 'expenses_php',
      'net_subsidies_php', 'net_non_operating_php', 'surplus_deficit_php',
      'cash_beginning_php', 'net_cash_flow_php', 'cash_ending_php', 'audit_opinion',
    ];
    const rows = financials.map((f) => [
      f.fy, meta.name, meta.type, meta.province, meta.region, meta.psgc, f.std,
      f.submitted, f.assets, f.liabilities, f.equity, f.revenue, f.expenses,
      f.subsidies, f.nonOp, f.surplus, f.cashBeg, f.netCf, f.cashEnd,
      derived.opByYr.get(f.fy)?.opinion ?? '',
    ]);
    downloadCsv(`${meta.slug}-2002-2025.csv`, headers, rows);
  };

  return (
    <div>
      {/* Top Breadcrumb & Actions */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginBottom: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', fontSize: 13 }}>
          <button type="button" className="btn" onClick={onBack}>
            <ArrowLeft size={14} /> Overview
          </button>
          <span style={{ color: 'var(--ed-ink-4)' }}>/</span>
          <button
            type="button"
            className="btn"
            style={{ borderColor: 'var(--ed-rule-strong)', color: 'var(--ed-ink-2)' }}
            onClick={() => onOpenRegion(meta.region)}
          >
            {meta.region}
          </button>
          {meta.province && (
            <>
              <span style={{ color: 'var(--ed-ink-4)' }}>/</span>
              <span style={{ color: 'var(--ed-ink-2)', fontWeight: 500 }}>{meta.province}</span>
            </>
          )}
        </div>

        <button type="button" className="btn btn-primary" onClick={handleExportCsv}>
          <Download size={14} /> Download 24-Yr CSV
        </button>
      </div>

      {/* Locality Masthead Card */}
      <div className="ed-masthead" data-entity-hero="lgu" style={{ marginBottom: 24 }}>
        <div className="ed-masthead-inner locality-masthead-inner">
          <div className="ed-masthead-meta" style={{ marginBottom: 14, paddingBottom: 10 }}>
            <span>
              {fmtTierLabel(meta.type)} · {meta.region}
              {meta.islandGroup ? ` · ${meta.islandGroup}` : ''}
            </span>
            <span>
              {meta.psgc ? `PSGC ${meta.psgc}` : 'Historical Entity'}
              {meta.incomeClass ? ` · ${meta.incomeClass} Income Class` : ''}
              {meta.cityClass ? ` · ${meta.cityClass}` : ''}
            </span>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', gap: 18, flexWrap: 'wrap' }}>
            <div>
              <h1 className="ed-masthead-title" style={{ fontSize: 'clamp(24px, 3vw, 34px)' }}>
                {meta.type === 'province' ? `Province of ${meta.name}` : meta.name}
              </h1>
              <p className="ed-masthead-lede" style={{ fontSize: 14, marginTop: 8 }}>
                {meta.province ? `${meta.province}, ` : ''}
                {meta.region} · Financial reports across <strong>{financials.length} fiscal years</strong> ({derived.firstFin?.fy}–{derived.latestFin?.fy}).{' '}
                {derived.pop ? `2024 Census Reference Population: ${fmtInt(derived.pop)}.` : ''}
              </p>
            </div>
            {derived.latestOp && (
              <div className="locality-opinion-box">
                <div className="eyebrow" style={{ fontSize: 9.5, marginBottom: 4 }}>
                  Latest COA Audit Opinion (CY {derived.latestOp.fy})
                </div>
                <span className={opinionBadgeClass(derived.latestOp.opinion)}>
                  {derived.latestOp.opinion}
                </span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Citizen Health Cards (Understanding Your Locality vs Peer Median) */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-header">
            <span>Assets Per Resident (FY {derived.latestFin?.fy})</span>
            <Users size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(derived.assetsPc)}</div>
          <div className="kpi-sub">
            <span>Total Assets: {fmtPhpCompact(derived.latestFin?.assets)}</span>
            {derived.bench && derived.assetsPc !== null && (
              <span className={derived.assetsPc >= derived.bench.medianAssetsPc ? 'delta-up' : 'delta-down'}>
                · Peer median: {fmtPhpCompact(derived.bench.medianAssetsPc)}
              </span>
            )}
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Annual Revenue Per Resident</span>
            <FileSpreadsheet size={15} color="#4a6b5a" />
          </div>
          <div className="kpi-value">{fmtPhpCompact(derived.revPc)}</div>
          <div className="kpi-sub">
            <span>Revenue: {fmtPhpCompact(derived.latestFin?.revenue)}</span>
            {derived.bench && derived.revPc !== null && (
              <span className={derived.revPc >= derived.bench.medianRevPc ? 'delta-up' : 'delta-down'}>
                · Peer median: {fmtPhpCompact(derived.bench.medianRevPc)}
              </span>
            )}
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>24-Year Asset Growth</span>
            <ShieldCheck size={15} color="#08286e" />
          </div>
          <div className="kpi-value">{derived.cagr !== null ? `+${derived.cagr.toFixed(1)}%` : '—'}</div>
          <div className="kpi-sub">
            <span>Annualized CAGR ({derived.firstFin?.fy}–{derived.latestFin?.fy})</span>
            <span>· Liabilities/Assets: {fmtPct(derived.debtRatio)}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Audit Track Record</span>
            <CheckCircle2 size={15} color="#006939" />
          </div>
          <div className="kpi-value">
            {derived.unmodCount}/{opinions.length}
          </div>
          <div className="kpi-sub">
            <span>Unmodified opinions across {opinions.length} audited years</span>
          </div>
        </div>
      </div>

      {/* Audit Opinion History & Specific COA Findings */}
      {opinions.length > 0 && (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">
                COA Audit Opinions &amp; Specific Findings (CY {opinions[0].fy}–{opinions[opinions.length - 1].fy})
              </h3>
              <p className="card-subtitle">
                Click any year chip to inspect the exact COA audit issues (&ldquo;Reasons for Opinion other than Unmodified&rdquo;) and financial statements.
              </p>
            </div>
            {allFindings.length > 0 && (
              <div className="pill-group" role="group" aria-label="Audit findings scope">
                <button
                  type="button"
                  className={`pill-btn ${findingsScope === 'year' ? 'active' : ''}`}
                  onClick={() => {
                    setFindingsScope('year');
                    setFindingCatFilter('all');
                  }}
                >
                  {focusedOp ? `CY ${focusedOp.fy} (${focusedOp.findings?.length ?? 0})` : 'Selected Year'}
                </button>
                <button
                  type="button"
                  className={`pill-btn ${findingsScope === 'all' ? 'active' : ''}`}
                  onClick={() => {
                    setFindingsScope('all');
                    setFindingCatFilter('all');
                  }}
                >
                  All Audited Years ({allFindings.length})
                </button>
              </div>
            )}
          </div>
          <div className="card-body">
            <div className="opinion-strip">
              {opinions.map((op) => {
                const cnt = op.findings?.length ?? 0;
                const isSelected = focusedOp?.fy === op.fy && findingsScope === 'year';
                return (
                  <button
                    key={op.fy}
                    type="button"
                    className={`opinion-chip ${isSelected ? 'selected' : ''}`}
                    onClick={() => {
                      setSelectedFy(op.fy);
                      setSelectedOpFy(op.fy);
                      setFindingsScope('year');
                      setFindingCatFilter('all');
                    }}
                  >
                    <span className="opinion-chip-yr">{op.fy}</span>
                    <span className={opinionBadgeClass(op.opinion)} style={{ fontSize: 9, padding: '2px 5px' }}>
                      {op.opinion === 'Not Audited' ? 'No FS' : op.opinion}
                    </span>
                    <span className="opinion-chip-cnt">
                      {cnt > 0 ? `${cnt} ${cnt === 1 ? 'issue' : 'issues'}` : op.fy >= 2017 && op.opinion === 'Unmodified' ? 'Clean' : 'Summary'}
                    </span>
                  </button>
                );
              })}
            </div>

            {focusedOp && (
              <div className="findings-panel">
                <div className="findings-panel-head">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                    {findingsScope === 'all' ? (
                      <strong style={{ fontSize: 14, color: 'var(--ed-ink)' }}>
                        All Extracted COA Findings ({scopedFindings.length} issues across CY 2017–2025)
                      </strong>
                    ) : (
                      <>
                        <strong style={{ fontSize: 14, color: 'var(--ed-ink)' }}>
                          CY {focusedOp.fy} COA Findings
                        </strong>
                        <span className={opinionBadgeClass(focusedOp.opinion)}>{focusedOp.rawOpinion}</span>
                        <span className="mono" style={{ fontSize: 11.5, color: 'var(--ed-ink-3)' }}>
                          Source: {focusedOp.sourceFile} · p. {focusedOp.sourcePage}
                        </span>
                      </>
                    )}
                  </div>
                </div>

                {availableFindingCats.length > 1 && (
                  <div className="findings-cat-bar">
                    <button
                      type="button"
                      className={`finding-cat-pill ${findingCatFilter === 'all' ? 'active' : ''}`}
                      onClick={() => setFindingCatFilter('all')}
                    >
                      All Categories ({scopedFindings.length})
                    </button>
                    {availableFindingCats.map(([cat, cnt]) => (
                      <button
                        key={cat}
                        type="button"
                        className={`finding-cat-pill ${findingCatFilter === cat ? 'active' : ''}`}
                        onClick={() => setFindingCatFilter(cat)}
                      >
                        {cat} ({cnt})
                      </button>
                    ))}
                  </div>
                )}

                {visibleFindings.length > 0 ? (
                  <div className="finding-list">
                    {visibleFindings.map((f, i) => (
                      <article key={`${f.fy}-${f.idx}-${i}`} className="finding-card">
                        <div className="finding-card-head">
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                            <span className="mono finding-num">#{i + 1}</span>
                            {findingsScope === 'all' && (
                              <span className="badge badge-other">CY {f.fy} · {f.opinion}</span>
                            )}
                            <span className="finding-cat">{f.cat}</span>
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                            {f.amt !== null && (
                              <span className="finding-amt">{fmtPhpCompact(f.amt)} mentioned</span>
                            )}
                            <span className="mono" style={{ fontSize: 11, color: 'var(--ed-ink-3)' }}>
                              {f.sourceFile} p.{f.pg}
                            </span>
                          </div>
                        </div>
                        <p className="finding-text">{f.text}</p>
                      </article>
                    ))}
                  </div>
                ) : focusedOp.opinion === 'Unmodified' ? (
                  <div className="finding-empty-clean">
                    <CheckCircle2 size={16} color="#006939" style={{ flexShrink: 0, marginTop: 2 }} />
                    <div>
                      <strong>Clean (Unmodified) Opinion in CY {focusedOp.fy}:</strong> COA rendered an Unmodified opinion on the fairness of presentation of the financial statements with no listed exception reasons in Volume II Part I.
                      {allFindings.length > 0 && (
                        <div style={{ marginTop: 8 }}>
                          <button
                            type="button"
                            className="btn"
                            style={{ height: 30, padding: '0 10px', fontSize: 12 }}
                            onClick={() => {
                              setFindingsScope('all');
                              setFindingCatFilter('all');
                            }}
                          >
                            Show all {allFindings.length} historical COA findings (2017–2025)
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                ) : (
                  <div className="ed-scope-banner" style={{ marginBottom: 0, marginTop: 12 }}>
                    <Info size={16} color="#0b4fd9" style={{ flexShrink: 0, marginTop: 2 }} />
                    <div>
                      <strong>CY {focusedOp.fy} Opinion ({focusedOp.rawOpinion}):</strong> Detailed bullet-by-bullet COA exception findings are digitized for Volume II Part I tables (CY 2017–2025).
                      {focusedOp.fy < 2017 && ` Refer to ${focusedOp.sourceFile} p. ${focusedOp.sourcePage} for the historical narrative excerpt.`}
                      {allFindings.length > 0 && (
                        <div style={{ marginTop: 8 }}>
                          <button
                            type="button"
                            className="btn"
                            style={{ height: 30, padding: '0 10px', fontSize: 12 }}
                            onClick={() => {
                              setFindingsScope('all');
                              setFindingCatFilter('all');
                            }}
                          >
                            View {allFindings.length} digitized findings from CY 2017–2025
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Cross-Year Charts + Peer Overlay Comparison */}
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Multi-Decade Financial Trajectory ({derived.firstFin?.fy}–{derived.latestFin?.fy})</h2>
            <p className="card-subtitle">
              Switch between total pesos (₱M) and per-resident figures, or overlay another locality for side-by-side benchmarking.
            </p>
          </div>
          <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
            <div className="pill-group">
              <button
                type="button"
                className={`pill-btn ${chartMode === 'total' ? 'active' : ''}`}
                onClick={() => setChartMode('total')}
              >
                Total (₱M)
              </button>
              <button
                type="button"
                className={`pill-btn ${chartMode === 'perCapita' ? 'active' : ''}`}
                disabled={!derived.pop}
                onClick={() => setChartMode('perCapita')}
              >
                Per Resident (₱)
              </button>
            </div>
          </div>
        </div>

        <div className="toolbar" style={{ justifyContent: 'space-between' }}>
          <div className="locality-peer-row">
            <span className="eyebrow" style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <GitCompare size={14} color="#0b4fd9" /> Compare Peer LGU:
            </span>
            <div className="locality-peer-search">
              <LocalitySearch
                directory={directory}
                onSelect={handleSelectPeer}
                excludeSlug={meta.slug}
                compact
                placeholder="Pick another City, Municipality, or Province to overlay..."
              />
            </div>
          </div>
          {peerDossier && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span className="badge badge-wd">Comparing: {peerDossier.meta.name}</span>
              <button type="button" className="btn" style={{ height: 30, padding: '0 9px' }} onClick={() => setPeerDossier(null)}>
                <X size={13} /> Clear
              </button>
            </div>
          )}
        </div>

        <div className="card-body">
          <div className="grid-2" style={{ marginBottom: 20 }}>
            <div>
              <div className="eyebrow" style={{ marginBottom: 8 }}>
                Assets, Equity &amp; Liabilities ({unitLabel})
              </div>
              <div style={{ width: '100%', height: 290 }}>
                <ResponsiveContainer>
                  <AreaChart data={derived.chartSeries} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" />
                    <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => fmtInt(v)} />
                    <Tooltip
                      formatter={(val: unknown, name: unknown) => [
                        chartMode === 'perCapita' ? `₱${fmtInt(Number(val))}/res` : `₱${fmtInt(Number(val))}M`,
                        String(name),
                      ]}
                      contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Area type="monotone" dataKey="Assets" stroke="#0b4fd9" fill="#e8efff" strokeWidth={2.2} connectNulls />
                    <Area type="monotone" dataKey="Equity" stroke="#4a6b5a" fill="#edf3f0" strokeWidth={1.8} connectNulls />
                    <Area type="monotone" dataKey="Liabilities" stroke="#b8893a" fill="#fbf6ec" strokeWidth={1.6} connectNulls />
                    {peerDossier && (
                      <Line
                        type="monotone"
                        dataKey="PeerAssets"
                        name={`${peerDossier.meta.name} Assets`}
                        stroke="#c8102e"
                        strokeWidth={2.2}
                        strokeDasharray="5 3"
                        dot={false}
                        connectNulls
                      />
                    )}
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div>
              <div className="eyebrow" style={{ marginBottom: 8 }}>
                Annual Revenue, Expenses &amp; Surplus ({unitLabel})
              </div>
              <div style={{ width: '100%', height: 290 }}>
                <ResponsiveContainer>
                  <ComposedChart data={derived.chartSeries} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" />
                    <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => fmtInt(v)} />
                    <Tooltip
                      formatter={(val: unknown, name: unknown) => [
                        chartMode === 'perCapita' ? `₱${fmtInt(Number(val))}/res` : `₱${fmtInt(Number(val))}M`,
                        String(name),
                      ]}
                      contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }}
                    />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Bar dataKey="Revenue" fill="#0b4fd9" />
                    <Bar dataKey="Expenses" fill="#9fb2cc" />
                    <Line type="monotone" dataKey="Surplus" stroke="#006939" strokeWidth={2} dot={{ r: 2 }} connectNulls />
                    {peerDossier && (
                      <Line
                        type="monotone"
                        dataKey="PeerRevenue"
                        name={`${peerDossier.meta.name} Revenue`}
                        stroke="#c8102e"
                        strokeWidth={2}
                        strokeDasharray="5 3"
                        dot={false}
                        connectNulls
                      />
                    )}
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div>
            <div className="eyebrow" style={{ marginBottom: 8 }}>
              Year-End Cash Position &amp; Net Cash Flow ({unitLabel})
            </div>
            <div style={{ width: '100%', height: 220 }}>
              <ResponsiveContainer>
                <LineChart data={derived.chartSeries} margin={{ top: 6, right: 12, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" />
                  <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => fmtInt(v)} />
                  <Tooltip
                    formatter={(val: unknown, name: unknown) => [
                      chartMode === 'perCapita' ? `₱${fmtInt(Number(val))}/res` : `₱${fmtInt(Number(val))}M`,
                      String(name),
                    ]}
                    contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Line type="monotone" dataKey="CashEnd" name="Cash Ending Balance" stroke="#08286e" strokeWidth={2.2} connectNulls />
                  <Line type="monotone" dataKey="NetCf" name="Net Cash Flow" stroke="#4a6b5a" strokeWidth={1.8} dot={false} connectNulls />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>

      {/* Reconstructed Financial Statements for Selected Fiscal Year */}
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Reconstructed Financial Statements — CY {activeFin?.fy}</h2>
            <p className="card-subtitle">
              Accounting Standard: <strong>{activeFin?.std}</strong> · Source: <code>{activeFin?.sourceFile}</code> p. {activeFin?.sourcePage}
              {activeHist && ' · Expanded 2002–2007 Balance Sheet & Income sub-accounts included'}
            </p>
          </div>
          <div className="pill-group">
            <button
              type="button"
              className={`pill-btn ${!compactNums ? 'active' : ''}`}
              onClick={() => setCompactNums(false)}
            >
              Exact Pesos (₱)
            </button>
            <button
              type="button"
              className={`pill-btn ${compactNums ? 'active' : ''}`}
              onClick={() => setCompactNums(true)}
            >
              Compact (₱M/B)
            </button>
          </div>
        </div>

        {/* Year Switcher Ribbon */}
        <div className="ed-year-subbar" style={{ margin: 0, borderLeft: 'none', borderRight: 'none', borderTop: 'none' }}>
          <div className="eyebrow" style={{ marginBottom: 8 }}>Select Fiscal Year Statement</div>
          <div className="ed-year-subbar-buttons">
            {financials.map((f) => (
              <button
                key={f.fy}
                type="button"
                className={`ed-subyear-btn ${activeFin?.fy === f.fy ? 'active' : ''}`}
                onClick={() => setSelectedFy(f.fy)}
              >
                {f.fy}
              </button>
            ))}
          </div>
        </div>

        {activeFin && (
          <div className="card-body">
            {activeFin.submitted === 0 && (
              <div className="ed-scope-banner" style={{ borderLeftColor: 'var(--ed-red)' }}>
                <Info size={16} color="#c8102e" />
                <div>
                  <strong>No Financial Statements Submitted in CY {activeFin.fy}:</strong> COA recorded dashes for this LGU in {activeFin.sourceFile}.
                </div>
              </div>
            )}

            <div className="fs-grid">
              {/* 1. Statement of Financial Position (Balance Sheet) */}
              <div className="fs-statement">
                <div className="fs-statement-head">
                  <div className="fs-statement-gov">{meta.type === 'province' ? `Province of ${meta.name}` : meta.name}</div>
                  <div className="fs-statement-title">Statement of Financial Position</div>
                  <div className="fs-statement-sub">
                    As of December 31, {activeFin.fy} ({activeFin.std})
                  </div>
                </div>
                <div className="table-wrap">
                  <table className="fs-table">
                  <thead>
                    <tr>
                      <th>Account / Line Item</th>
                      <th className="num">CY {activeFin.fy}</th>
                      <th className="num">{prevFin ? `CY ${prevFin.fy}` : 'Prior'}</th>
                      <th className="num">YoY</th>
                    </tr>
                  </thead>
                  <tbody>
                    <tr className="fs-section"><td colSpan={4}>Assets</td></tr>
                    {activeHist ? (
                      <>
                        <tr className="fs-indent">
                          <td>Cash &amp; Cash Equivalents</td>
                          <td className="num">{fmtPhpStatement(activeHist.cash, compactNums)}</td>
                          <td className="num">—</td><td className="num">—</td>
                        </tr>
                        <tr className="fs-indent">
                          <td>Receivables</td>
                          <td className="num">{fmtPhpStatement(activeHist.receivables, compactNums)}</td>
                          <td className="num">—</td><td className="num">—</td>
                        </tr>
                        <tr className="fs-indent">
                          <td>Inventories &amp; Prepayments</td>
                          <td className="num">{fmtPhpStatement(activeHist.inventories, compactNums)}</td>
                          <td className="num">—</td><td className="num">—</td>
                        </tr>
                        <tr className="fs-subtotal">
                          <td>Total Current Assets</td>
                          <td className="num">{fmtPhpStatement(activeHist.totalCurrentAssets, compactNums)}</td>
                          <td className="num">—</td><td className="num">—</td>
                        </tr>
                        <tr className="fs-indent">
                          <td>Investments</td>
                          <td className="num">{fmtPhpStatement(activeHist.investments, compactNums)}</td>
                          <td className="num">—</td><td className="num">—</td>
                        </tr>
                        <tr className="fs-indent">
                          <td>Property, Plant &amp; Equipment (Net)</td>
                          <td className="num">{fmtPhpStatement(activeHist.ppe, compactNums)}</td>
                          <td className="num">—</td><td className="num">—</td>
                        </tr>
                        <tr className="fs-indent">
                          <td>Other Assets</td>
                          <td className="num">{fmtPhpStatement(activeHist.otherAssets, compactNums)}</td>
                          <td className="num">—</td><td className="num">—</td>
                        </tr>
                      </>
                    ) : (
                      <tr>
                        <td>Current &amp; Non-Current Assets (Consolidated)</td>
                        <td className="num">{fmtPhpStatement(activeFin.assets, compactNums)}</td>
                        <td className="num">{fmtPhpStatement(prevFin?.assets, compactNums)}</td>
                        <td className="num">{fmtDelta(activeFin.assets, prevFin?.assets)}</td>
                      </tr>
                    )}
                    <tr className="fs-total">
                      <td>TOTAL ASSETS</td>
                      <td className="num">{fmtPhpStatement(activeFin.assets, compactNums)}</td>
                      <td className="num">{fmtPhpStatement(prevFin?.assets, compactNums)}</td>
                      <td className="num">{fmtDelta(activeFin.assets, prevFin?.assets)}</td>
                    </tr>

                    <tr className="fs-section"><td colSpan={4}>Liabilities &amp; Government Equity</td></tr>
                    {activeHist && (
                      <>
                        <tr className="fs-indent">
                          <td>Current Liabilities</td>
                          <td className="num">{fmtPhpStatement(activeHist.currentLiab, compactNums)}</td>
                          <td className="num">—</td><td className="num">—</td>
                        </tr>
                        <tr className="fs-indent">
                          <td>Long-Term Liabilities</td>
                          <td className="num">{fmtPhpStatement(activeHist.ltLiab, compactNums)}</td>
                          <td className="num">—</td><td className="num">—</td>
                        </tr>
                        <tr className="fs-indent">
                          <td>Deferred Credits</td>
                          <td className="num">{fmtPhpStatement(activeHist.deferredCredits, compactNums)}</td>
                          <td className="num">—</td><td className="num">—</td>
                        </tr>
                      </>
                    )}
                    <tr>
                      <td>Total Liabilities</td>
                      <td className="num">{fmtPhpStatement(activeFin.liabilities, compactNums)}</td>
                      <td className="num">{fmtPhpStatement(prevFin?.liabilities, compactNums)}</td>
                      <td className="num">{fmtDelta(activeFin.liabilities, prevFin?.liabilities)}</td>
                    </tr>
                    <tr>
                      <td>Government Equity</td>
                      <td className="num">{fmtPhpStatement(activeFin.equity, compactNums)}</td>
                      <td className="num">{fmtPhpStatement(prevFin?.equity, compactNums)}</td>
                      <td className="num">{fmtDelta(activeFin.equity, prevFin?.equity)}</td>
                    </tr>
                    <tr className="fs-total">
                      <td>TOTAL LIABILITIES &amp; EQUITY</td>
                      <td className="num">
                        {fmtPhpStatement(
                          activeFin.liabilities !== null && activeFin.equity !== null
                            ? activeFin.liabilities + activeFin.equity
                            : activeFin.assets,
                          compactNums
                        )}
                      </td>
                      <td className="num">
                        {fmtPhpStatement(
                          prevFin && prevFin.liabilities !== null && prevFin.equity !== null
                            ? prevFin.liabilities + prevFin.equity
                            : prevFin?.assets,
                          compactNums
                        )}
                      </td>
                      <td className="num">{fmtDelta(activeFin.assets, prevFin?.assets)}</td>
                    </tr>
                  </tbody>
                </table>
                </div>
              </div>

              {/* 2. Statement of Financial Performance & Cash Flows */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
                <div className="fs-statement">
                  <div className="fs-statement-head">
                    <div className="fs-statement-gov">{meta.type === 'province' ? `Province of ${meta.name}` : meta.name}</div>
                    <div className="fs-statement-title">Statement of Financial Performance</div>
                    <div className="fs-statement-sub">
                      For the Year Ended December 31, {activeFin.fy} ({activeFin.std})
                    </div>
                  </div>
                  <div className="table-wrap">
                  <table className="fs-table">
                    <thead>
                      <tr>
                        <th>Line Item</th>
                        <th className="num">CY {activeFin.fy}</th>
                        <th className="num">{prevFin ? `CY ${prevFin.fy}` : 'Prior'}</th>
                        <th className="num">YoY</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr className="fs-section"><td colSpan={4}>Revenue / Operating Income</td></tr>
                      {activeHist && (
                        <>
                          <tr className="fs-indent">
                            <td>Internal Revenue Allotment (IRA)</td>
                            <td className="num">{fmtPhpStatement(activeHist.ira, compactNums)}</td>
                            <td className="num">—</td><td className="num">—</td>
                          </tr>
                          <tr className="fs-indent">
                            <td>Property Taxes (RPT / SET)</td>
                            <td className="num">{fmtPhpStatement(activeHist.propertyTax, compactNums)}</td>
                            <td className="num">—</td><td className="num">—</td>
                          </tr>
                          <tr className="fs-indent">
                            <td>Other Local Taxes &amp; Permits</td>
                            <td className="num">{fmtPhpStatement(activeHist.otherLocalTaxes, compactNums)}</td>
                            <td className="num">—</td><td className="num">—</td>
                          </tr>
                          <tr className="fs-indent">
                            <td>Service, Business &amp; Other Income</td>
                            <td className="num">{fmtPhpStatement(activeHist.serviceBusinessIncome, compactNums)}</td>
                            <td className="num">—</td><td className="num">—</td>
                          </tr>
                        </>
                      )}
                      <tr className="fs-subtotal">
                        <td>
                          {activeFin.std === 'NGAS'
                            ? 'Total Income'
                            : activeFin.revInclTransfers === 1
                            ? 'Total Revenue (incl. Transfers)'
                            : 'Total Operating Revenue'}
                        </td>
                        <td className="num">{fmtPhpStatement(activeFin.revenue, compactNums)}</td>
                        <td className="num">{fmtPhpStatement(prevFin?.revenue, compactNums)}</td>
                        <td className="num">{fmtDelta(activeFin.revenue, prevFin?.revenue)}</td>
                      </tr>

                      <tr className="fs-section"><td colSpan={4}>Less: Operating Expenses</td></tr>
                      {activeHist && (
                        <>
                          <tr className="fs-indent">
                            <td>Personal Services</td>
                            <td className="num">{fmtPhpStatement(activeHist.personalServices, compactNums)}</td>
                            <td className="num">—</td><td className="num">—</td>
                          </tr>
                          <tr className="fs-indent">
                            <td>Maintenance &amp; Other Operating (MOOE)</td>
                            <td className="num">{fmtPhpStatement(activeHist.mooe, compactNums)}</td>
                            <td className="num">—</td><td className="num">—</td>
                          </tr>
                          <tr className="fs-indent">
                            <td>Financial Expenses</td>
                            <td className="num">{fmtPhpStatement(activeHist.finExpenses, compactNums)}</td>
                            <td className="num">—</td><td className="num">—</td>
                          </tr>
                        </>
                      )}
                      <tr>
                        <td>Total Expenses</td>
                        <td className="num">{fmtPhpStatement(activeFin.expenses, compactNums)}</td>
                        <td className="num">{fmtPhpStatement(prevFin?.expenses, compactNums)}</td>
                        <td className="num">{fmtDelta(activeFin.expenses, prevFin?.expenses)}</td>
                      </tr>

                      {(activeFin.subsidies !== null || activeFin.nonOp !== null || activeHist) && (
                        <>
                          <tr className="fs-section"><td colSpan={4}>Transfers, Subsidies &amp; Non-Operating Items</td></tr>
                          {activeFin.subsidies !== null && (
                            <tr>
                              <td>Net Financial Assistance / Subsidy</td>
                              <td className="num">{fmtPhpStatement(activeFin.subsidies, compactNums)}</td>
                              <td className="num">{fmtPhpStatement(prevFin?.subsidies, compactNums)}</td>
                              <td className="num">—</td>
                            </tr>
                          )}
                          {activeFin.nonOp !== null && (
                            <tr>
                              <td>Net Other Non-Operating Income/(Losses)</td>
                              <td className="num">{fmtPhpStatement(activeFin.nonOp, compactNums)}</td>
                              <td className="num">{fmtPhpStatement(prevFin?.nonOp, compactNums)}</td>
                              <td className="num">—</td>
                            </tr>
                          )}
                          {activeHist && (
                            <>
                              <tr className="fs-indent">
                                <td>Subsidies Received From NGAs/LGUs</td>
                                <td className="num">{fmtPhpStatement(activeHist.subsidiesFrom, compactNums)}</td>
                                <td className="num">—</td><td className="num">—</td>
                              </tr>
                              <tr className="fs-indent">
                                <td>Less: Subsidies / Donations Granted</td>
                                <td className="num">{fmtPhpStatement(activeHist.subsidiesTo, compactNums)}</td>
                                <td className="num">—</td><td className="num">—</td>
                              </tr>
                            </>
                          )}
                        </>
                      )}

                      <tr className="fs-total">
                        <td>{activeFin.std === 'NGAS' ? 'NET INCOME / (LOSS)' : 'SURPLUS / (DEFICIT)'}</td>
                        <td className="num">{fmtPhpStatement(activeFin.surplus, compactNums)}</td>
                        <td className="num">{fmtPhpStatement(prevFin?.surplus, compactNums)}</td>
                        <td className="num">{fmtDelta(activeFin.surplus, prevFin?.surplus)}</td>
                      </tr>
                    </tbody>
                  </table>
                  </div>
                </div>

                {/* 3. Statement of Cash Flows */}
                <div className="fs-statement">
                  <div className="fs-statement-head">
                    <div className="fs-statement-title" style={{ fontSize: 14 }}>Statement of Cash Flows</div>
                  </div>
                  <div className="table-wrap">
                  <table className="fs-table">
                    <tbody>
                      {activeHist && (
                        <>
                          <tr className="fs-indent">
                            <td>Net Cash from Operating Activities</td>
                            <td className="num">{fmtPhpStatement(activeHist.cashOp, compactNums)}</td>
                            <td className="num">—</td>
                          </tr>
                          <tr className="fs-indent">
                            <td>Net Cash from Investing Activities</td>
                            <td className="num">{fmtPhpStatement(activeHist.cashInv, compactNums)}</td>
                            <td className="num">—</td>
                          </tr>
                          <tr className="fs-indent">
                            <td>Net Cash from Financing Activities</td>
                            <td className="num">{fmtPhpStatement(activeHist.cashFin, compactNums)}</td>
                            <td className="num">—</td>
                          </tr>
                        </>
                      )}
                      <tr>
                        <td>Net Increase / (Decrease) in Cash</td>
                        <td className="num">{fmtPhpStatement(activeFin.netCf, compactNums)}</td>
                        <td className="num">{fmtPhpStatement(prevFin?.netCf, compactNums)}</td>
                      </tr>
                      <tr>
                        <td>Add: Cash Balance, Beginning</td>
                        <td className="num">{fmtPhpStatement(activeFin.cashBeg, compactNums)}</td>
                        <td className="num">{fmtPhpStatement(prevFin?.cashBeg, compactNums)}</td>
                      </tr>
                      <tr className="fs-total">
                        <td>CASH BALANCE, ENDING</td>
                        <td className="num">{fmtPhpStatement(activeFin.cashEnd, compactNums)}</td>
                        <td className="num">{fmtPhpStatement(prevFin?.cashEnd, compactNums)}</td>
                      </tr>
                    </tbody>
                  </table>
                  </div>
                </div>
              </div>
            </div>

            {/* Accounting Identity Verification Footer */}
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap', padding: '12px 16px', background: 'var(--ed-paper-2)', border: '1px solid var(--ed-rule)' }}>
              <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap', fontSize: 12 }}>
                <span className="mono">
                  Assets = Liab + Equity Diff: <strong>{fmtPhpStatement(activeFin.eqDiff, true)}</strong>
                </span>
                <span className="mono">
                  Surplus Check Diff: <strong>{fmtPhpStatement(activeFin.surDiff, true)}</strong>
                </span>
                <span className="mono">
                  Cash Flow Check Diff: <strong>{fmtPhpStatement(activeFin.cashDiff, true)}</strong>
                </span>
              </div>
              {activeOp && (
                <div style={{ fontSize: 12 }}>
                  CY {activeOp.fy} Opinion: <span className={opinionBadgeClass(activeOp.opinion)}>{activeOp.rawOpinion}</span>
                </div>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Barangay Grassroots Panel (if city/municipality has barangay aggregates 2010-2025) */}
      {barangays.length > 0 && (
        <div className="card">
          <div className="card-header">
            <div>
              <h3 className="card-title">Component Barangays Aggregate Financials ({barangays[0].fy}–{barangays[barangays.length - 1].fy})</h3>
              <p className="card-subtitle">
                Combined finances of all {barangays[barangays.length - 1].totalBrgys ?? '—'} barangays under {meta.name} (latest FS submission rate: {fmtPct(barangays[barangays.length - 1].subRate)}).
              </p>
            </div>
          </div>
          <div className="card-body">
            <div style={{ width: '100%', height: 240 }}>
              <ResponsiveContainer>
                <ComposedChart
                  data={barangays.map((b) => ({
                    year: String(b.fy),
                    Assets: b.assets ? Number((b.assets / 1e6).toFixed(2)) : 0,
                    Revenue: b.revenue ? Number((b.revenue / 1e6).toFixed(2)) : 0,
                    SubRate: b.subRate ?? 0,
                  }))}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="#dbe3ef" />
                  <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                  <YAxis yAxisId="left" tick={{ fontSize: 11 }} tickFormatter={(v) => `₱${v}M`} />
                  <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} domain={[0, 100]} tickFormatter={(v) => `${v}%`} />
                  <Tooltip contentStyle={{ borderRadius: 0, border: '1px solid #08286e', fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar yAxisId="left" dataKey="Assets" name="Barangays Assets (₱M)" fill="#0b4fd9" />
                  <Bar yAxisId="left" dataKey="Revenue" name="Barangays Revenue (₱M)" fill="#4a6b5a" />
                  <Line yAxisId="right" type="monotone" dataKey="SubRate" name="FS Submission %" stroke="#b8893a" strokeWidth={2} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}

      {/* Full 24-Year Historical Ledger */}
      <div className="card">
        <div className="card-header">
          <div>
            <h3 className="card-title">Complete Historical Financial Ledger (CY {derived.firstFin?.fy}–{derived.latestFin?.fy})</h3>
            <p className="card-subtitle">Click any row to open that year&rsquo;s full reconstructed statements above.</p>
          </div>
        </div>
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Year</th>
                <th>Std</th>
                <th className="num">Assets</th>
                <th className="num">Liabilities</th>
                <th className="num">Equity</th>
                <th className="num">Revenue</th>
                <th className="num">Expenses</th>
                <th className="num">Surplus/(Deficit)</th>
                <th className="num">Cash End</th>
                <th>Audit Opinion</th>
              </tr>
            </thead>
            <tbody>
              {[...financials].reverse().map((f) => {
                const op = derived.opByYr.get(f.fy);
                return (
                  <tr
                    key={f.fy}
                    className="clickable"
                    style={{ background: selectedFy === f.fy ? 'var(--ed-navy-tint)' : undefined }}
                    onClick={() => setSelectedFy(f.fy)}
                  >
                    <td className="mono" style={{ fontWeight: 700, color: 'var(--ed-navy)' }}>{f.fy}</td>
                    <td><span className="badge badge-other">{f.std}</span></td>
                    <td className="num" style={{ fontWeight: 600 }}>{fmtPhpCompact(f.assets)}</td>
                    <td className="num">{fmtPhpCompact(f.liabilities)}</td>
                    <td className="num">{fmtPhpCompact(f.equity)}</td>
                    <td className="num">{fmtPhpCompact(f.revenue)}</td>
                    <td className="num">{fmtPhpCompact(f.expenses)}</td>
                    <td className="num">{fmtPhpCompact(f.surplus)}</td>
                    <td className="num">{fmtPhpCompact(f.cashEnd)}</td>
                    <td>
                      {op ? <span className={opinionBadgeClass(op.opinion)}>{op.opinion}</span> : '—'}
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

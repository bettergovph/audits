import { useEffect, useMemo, useState } from 'react';
import {
  ArrowRight,
  BookOpen,
  Building2,
  Code2,
  FileText,
  Landmark,
  ShieldCheck,
} from 'lucide-react';
import type {
  NgaDepartmentIndexEntry,
  NgaOverviewData,
  OverviewData,
  SourcesMethodologyData,
} from '../types';
import { fmtInt, fmtPhpCompact } from '../utils/format';

interface Props {
  overview: OverviewData | null;
  ngaDepartments: NgaDepartmentIndexEntry[];
  sourcesData: SourcesMethodologyData | null;
  loadNgaOverview: () => Promise<NgaOverviewData | null>;
  onOpenNgaOverview: () => void;
  onOpenNgaDepartments: () => void;
  onOpenNgaDepartment: (slug: string) => void;
  onOpenNgaYear: (year: number) => void;
  onOpenLguOverview: () => void;
  onOpenLguDirectory: () => void;
  onOpenLguRegions: () => void;
  onOpenLguYear: (year: number) => void;
  onOpenLguOpinions: () => void;
  onOpenLgu: (slug: string) => void;
  onOpenSources: () => void;
  onOpenMethodology: () => void;
}

export function HomePage({
  overview,
  ngaDepartments,
  sourcesData,
  loadNgaOverview,
  onOpenNgaOverview,
  onOpenNgaDepartments,
  onOpenNgaDepartment,
  onOpenNgaYear,
  onOpenLguOverview,
  onOpenLguDirectory,
  onOpenLguRegions,
  onOpenLguYear,
  onOpenLguOpinions,
  onOpenLgu,
  onOpenSources,
  onOpenMethodology,
}: Props) {
  const [ngaOverview, setNgaOverview] = useState<NgaOverviewData | null>(null);

  useEffect(() => {
    let cancelled = false;
    loadNgaOverview()
      .then((res) => {
        if (!cancelled) setNgaOverview(res);
      })
      .catch(() => {
        // Rendered fallback gracefully handled below
      });
    return () => {
      cancelled = true;
    };
  }, [loadNgaOverview]);

  const y2025Nga = useMemo(() => {
    if (!ngaOverview?.years.length) return null;
    return ngaOverview.years.find((y) => y.year === 2025) ?? ngaOverview.years[0];
  }, [ngaOverview]);

  const y2025Lgu = useMemo(() => {
    if (!overview?.nationalByYear.length) return null;
    return (
      overview.nationalByYear.find((y) => y.year === 2025) ??
      overview.nationalByYear[overview.nationalByYear.length - 1]
    );
  }, [overview]);

  const activeDeptsCount = useMemo(
    () => ngaDepartments.filter((d) => d.isActive).length,
    [ngaDepartments]
  );

  const topDepts = useMemo(() => {
    return ngaDepartments
      .filter((d) => d.isActive)
      .slice()
      .sort((a, b) => (b.latestAllotments ?? 0) - (a.latestAllotments ?? 0))
      .slice(0, 5);
  }, [ngaDepartments]);

  const topCities = useMemo(() => {
    return (overview?.highlights.topCities ?? []).slice(0, 5);
  }, [overview]);

  const summary = sourcesData?.summary;

  return (
    <div>
      {/* Unified Headline KPI Strip */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-header">
            <span>CY 2025 National Assets</span>
            <Landmark size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{y2025Nga ? fmtPhpCompact(y2025Nga.assets) : '—'}</div>
          <div className="kpi-sub">
            <span>Allotments: {y2025Nga ? fmtPhpCompact(y2025Nga.allotments) : '—'}</span>
            <span>· {y2025Nga?.departmentCount ?? 36} depts</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>CY 2025 Local Gov Assets</span>
            <Building2 size={15} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{y2025Lgu ? fmtPhpCompact(y2025Lgu.all.assets) : '—'}</div>
          <div className="kpi-sub">
            <span>Revenue: {y2025Lgu ? fmtPhpCompact(y2025Lgu.all.revenue) : '—'}</span>
            <span>· {y2025Lgu ? fmtInt(y2025Lgu.all.lguCount) : '1,723'} LGUs</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Official COA Source PDFs</span>
            <FileText size={15} color="#08286e" />
          </div>
          <div className="kpi-value">{summary ? `${summary.totalPdfs} PDFs` : '100 PDFs'}</div>
          <div className="kpi-sub">
            <span>{summary ? `${summary.ngaPdfs} NGA + ${summary.lguPdfs} LGU` : '53 NGA + 47 LGU'}</span>
            <span>· {summary ? `${fmtInt(summary.totalPdfPages)} pp.` : '42,882 pp.'}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Provenance &amp; Quality Checks</span>
            <ShieldCheck size={15} color="#006939" />
          </div>
          <div className="kpi-value">
            {summary ? `${summary.checksExact}/${summary.totalChecks} Exact` : '155/181 Exact'}
          </div>
          <div className="kpi-sub">
            <span className="delta-up">
              {summary ? `${summary.checksWarn} warnings` : '0 warnings'}
            </span>
            <span>
              · {summary ? `${summary.spotChecksPassed}/${summary.totalPdfs} PDFs` : '100/100 PDFs'}
            </span>
          </div>
        </div>
      </div>

      {/* Two Primary Scope Pillars: National & Local */}
      <div className="grid-2">
        {/* National Government Agencies Card */}
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">National Government Financial Reports</h2>
              <p className="card-subtitle">
                CY 1997–2025 (29 Fiscal Years) · 53 COA Volumes · Pre-NGAS → NGAS → PPSAS → IPSAS
              </p>
            </div>
            <button type="button" className="btn btn-primary" onClick={onOpenNgaOverview}>
              Explore National <ArrowRight size={14} />
            </button>
          </div>
          <div className="toolbar">
            <button type="button" className="btn" onClick={onOpenNgaOverview}>
              National Overview
            </button>
            <button type="button" className="btn" onClick={onOpenNgaDepartments}>
              By Department ({activeDeptsCount || 36})
            </button>
            <button type="button" className="btn" onClick={() => onOpenNgaYear(2025)}>
              CY 2025 Report
            </button>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Top CY 2025 Departments</th>
                  <th className="num">Allotments</th>
                  <th className="num">Total Assets</th>
                </tr>
              </thead>
              <tbody>
                {topDepts.length === 0 ? (
                  <tr>
                    <td colSpan={3} style={{ textAlign: 'center', color: 'var(--ed-ink-3)', padding: 20 }}>
                      Loading National Government departments…
                    </td>
                  </tr>
                ) : (
                  topDepts.map((d) => (
                    <tr
                      key={d.slug}
                      className="clickable"
                      onClick={() => onOpenNgaDepartment(d.slug)}
                    >
                      <td>
                        <div className="cell-primary">
                          <span className="badge badge-nga" style={{ marginRight: 8 }}>
                            {d.code}
                          </span>
                          {d.name}
                        </div>
                      </td>
                      <td className="num" style={{ fontWeight: 600 }}>
                        {fmtPhpCompact(d.latestAllotments)}
                      </td>
                      <td className="num">{fmtPhpCompact(d.latestAssets)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Local Government Units Card */}
        <div className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Local Government Financial Reports</h2>
              <p className="card-subtitle">
                CY 2002–2025 (24 Fiscal Years) · 47 COA Volumes · 18 Regions · {overview ? fmtInt(overview.entityCount) : '1,927'} Entities
              </p>
            </div>
            <button type="button" className="btn btn-primary" onClick={onOpenLguOverview}>
              Explore LGU <ArrowRight size={14} />
            </button>
          </div>
          <div className="toolbar">
            <button type="button" className="btn" onClick={onOpenLguOverview}>
              LGU Overview
            </button>
            <button type="button" className="btn" onClick={onOpenLguDirectory}>
              LGU Directory
            </button>
            <button type="button" className="btn" onClick={onOpenLguRegions}>
              18 Regions
            </button>
            <button type="button" className="btn" onClick={() => onOpenLguYear(2025)}>
              CY 2025 Report
            </button>
            <button type="button" className="btn" onClick={onOpenLguOpinions}>
              Opinions
            </button>
          </div>
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Top CY 2025 Cities</th>
                  <th className="num">Total Assets</th>
                  <th className="num">Revenue</th>
                </tr>
              </thead>
              <tbody>
                {topCities.length === 0 ? (
                  <tr>
                    <td colSpan={3} style={{ textAlign: 'center', color: 'var(--ed-ink-3)', padding: 20 }}>
                      Loading Local Government entities…
                    </td>
                  </tr>
                ) : (
                  topCities.map((c) => (
                    <tr
                      key={c.slug}
                      className="clickable"
                      onClick={() => onOpenLgu(c.slug)}
                    >
                      <td>
                        <div className="cell-primary">{c.name}</div>
                        <div className="cell-secondary">{c.region}</div>
                      </td>
                      <td className="num" style={{ fontWeight: 600 }}>
                        {fmtPhpCompact(c.assets)}
                      </td>
                      <td className="num">{fmtPhpCompact(c.revenue)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Provenance, Methodology & Open API Row */}
      <div className="grid-3">
        <div className="card">
          <div className="card-header">
            <h3 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <FileText size={16} color="#0b4fd9" />
              Data Sources &amp; R2 Archive
            </h3>
          </div>
          <div className="card-body">
            <p style={{ marginTop: 0, color: 'var(--ed-ink-2)', fontSize: 13.5, lineHeight: 1.6 }}>
              Inspect all {summary?.totalPdfs ?? 100} official COA Annual Financial Report PDFs ({summary?.totalPdfSizeLabel ?? '783.22 MB'}) hosted on Cloudflare R2, complete with SHA-256 checksums, SQLite databases, and CSV exports.
            </p>
            <button type="button" className="btn" onClick={onOpenSources}>
              Browse Source PDFs <ArrowRight size={14} />
            </button>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <BookOpen size={16} color="#0b4fd9" />
              Methodology &amp; Quality Checks
            </h3>
          </div>
          <div className="card-body">
            <p style={{ marginTop: 0, color: 'var(--ed-ink-2)', fontSize: 13.5, lineHeight: 1.6 }}>
              Review the extraction rules across four accounting regimes and filter all {summary?.totalChecks ?? 181} automated cross-checks ({summary?.checksExact ?? 155} exact, {summary?.checksExplained ?? 26} explained, {summary?.checksWarn ?? 0} warnings).
            </p>
            <button type="button" className="btn" onClick={onOpenMethodology}>
              Inspect Audit Ledger <ArrowRight size={14} />
            </button>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h3 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <Code2 size={16} color="#0b4fd9" />
              Public REST API &amp; MCP Server
            </h3>
          </div>
          <div className="card-body">
            <p style={{ marginTop: 0, color: 'var(--ed-ink-2)', fontSize: 13.5, lineHeight: 1.6 }}>
              Query machine-readable public-finance endpoints via our CORS-open REST API (<code className="ed-code">/api/v1</code>) or connect AI agents via Streamable HTTP MCP (<code className="ed-code">/mcp</code>).
            </p>
            <a className="btn" href="/docs" style={{ textDecoration: 'none' }}>
              Open API &amp; MCP Docs <ArrowRight size={14} />
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}

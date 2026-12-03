import { useMemo, useState } from 'react';
import { Check, Copy, Download, ExternalLink, FileText, Search, ShieldCheck } from 'lucide-react';
import type { SourcesMethodologyData } from '../types';
import { downloadCsv, fmtInt } from '../utils/format';
import { buildR2Url, getR2BaseUrl } from '../utils/r2';

interface Props {
  data: SourcesMethodologyData | null;
  loading: boolean;
  onOpenNgaYear: (yr: number) => void;
  onOpenLguYear: (yr: number) => void;
  onOpenMethodology: () => void;
}

export function SourcesTab({
  data,
  loading,
  onOpenNgaYear,
  onOpenLguYear,
  onOpenMethodology,
}: Props) {
  const [scopeFilter, setScopeFilter] = useState<'ALL' | 'NGA' | 'LGU'>('ALL');
  const [q, setQ] = useState('');
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const copyText = (id: string, value: string) => {
    navigator.clipboard?.writeText(value).catch(() => {});
    setCopiedId(id);
    window.setTimeout(() => setCopiedId((curr) => (curr === id ? null : curr)), 1600);
  };

  const filteredDocs = useMemo(() => {
    if (!data) return [];
    const ql = q.trim().toLowerCase();
    return data.documents.filter((d) => {
      if (scopeFilter !== 'ALL' && d.scope !== scopeFilter) return false;
      if (ql) {
        const hay = `${d.filename} ${d.title} ${d.scope} ${d.year} ${d.volume} ${d.sha256} ${d.accountingStandard}`.toLowerCase();
        if (!hay.includes(ql)) return false;
      }
      return true;
    });
  }, [data, scopeFilter, q]);

  if (loading || !data) {
    return (
      <div className="card">
        <div className="card-body">Loading COA source PDF manifest &amp; provenance ledger…</div>
      </div>
    );
  }

  const { summary } = data;
  const r2Base = getR2BaseUrl(data.defaultR2BaseUrl);
  const citationText = `BetterGov.ph Civic Tech (2026). Philippine Public Audits Explorer (audits.bettergov.ph): Commission on Audit Annual Financial Reports — National Government Agencies (CY 1997–2025) & Local Government Units (CY 2002–2025). Reconstructed from ${summary.totalPdfs} official COA AFR PDFs (${fmtInt(summary.totalPdfPages)} pp., ${summary.totalPdfSizeLabel}). Commit ${data.gitCommit}.`;

  return (
    <div>
      {/* KPI Summary Strip */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-header">
            <span>Published Source PDFs</span>
            <FileText size={16} color="#0b4fd9" />
          </div>
          <div className="kpi-value">{summary.totalPdfs} PDFs</div>
          <div className="kpi-sub">
            <span>{summary.ngaPdfs} NGA · {summary.lguPdfs} LGU</span>
            <span>· {fmtInt(summary.totalPdfPages)} pp. · {summary.totalPdfSizeLabel}</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Normalized CSV Exports</span>
            <Download size={16} color="#08286e" />
          </div>
          <div className="kpi-value">{summary.totalCsvFiles} files</div>
          <div className="kpi-sub">
            <span>{fmtInt(summary.totalCsvRows)} total rows</span>
            <span>· {summary.totalCidErrors} CID errors</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Web Explorer JSONs</span>
            <FileText size={16} color="#4a6b5a" />
          </div>
          <div className="kpi-value">{fmtInt(summary.webBundleCount)} bundles</div>
          <div className="kpi-sub">
            <span>NGA (1997–2025) &amp; LGU (2002–2025)</span>
          </div>
        </div>

        <div className="kpi-card">
          <div className="kpi-header">
            <span>Provenance &amp; Cross-Checks</span>
            <ShieldCheck size={16} color="#006939" />
          </div>
          <div className="kpi-value">
            {summary.spotChecksPassed}/{summary.totalPdfs} PDFs
          </div>
          <div className="kpi-sub">
            <span className="delta-up">{summary.checksExact} EXACT</span>
            <span>· {summary.checksExplained} EXPLAINED</span>
            <span>· {summary.checksWarn} WARN</span>
          </div>
        </div>
      </div>

      {/* SECTION 1: ALL 100 SOURCE PDFs WITH SHA-256 & DIRECT SPOT-CHECKS */}
      <section id="documents" className="ed-section">
        <div className="ed-section-head">
          <p className="ed-section-eyebrow">SOURCE DOCUMENTS</p>
          <h2 className="ed-section-title">
            All {summary.totalPdfs} official COA Annual Financial Report PDFs
          </h2>
          <p className="ed-section-dek">
            Every figure in this explorer is extracted from these {summary.ngaPdfs} National Government (CY 1997–2025)
            and {summary.lguPdfs} Local Government (CY 2002–2025) Commission on Audit (COA) PDFs. Each volume carries
            its exact <code className="ed-code">pdfinfo</code> page count, full SHA-256 fingerprint, and verbatim{' '}
            <code className="ed-code">pdftotext</code> verification result.
          </p>
        </div>

        <div className="ed-r2-banner">
          <div>
            <strong>Cloudflare R2 Archive &amp; Public API / MCP:</strong> Source PDFs, CSVs &amp; SQLite warehouses hosted at{' '}
            <code className="ed-code">{r2Base}</code> · REST API <a href="/api/v1" style={{ color: '#0b4fd9', fontWeight: 600 }}>/api/v1</a> · MCP{' '}
            <a href="/docs" style={{ color: '#0b4fd9', fontWeight: 600 }}>/docs</a> (commit <code className="ed-code">{data.gitCommit}</code>).
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <a className="btn" href="/docs" style={{ textDecoration: 'none' }}>
              API &amp; MCP Docs →
            </a>
            <button type="button" className="btn btn-primary" onClick={onOpenMethodology}>
              View {summary.totalChecks} Quality Checks →
            </button>
          </div>
        </div>

        <div className="card">
          <div className="toolbar">
            <div className="pill-group" role="group" aria-label="Scope filter">
              <button
                type="button"
                className={`pill-btn ${scopeFilter === 'ALL' ? 'active' : ''}`}
                onClick={() => setScopeFilter('ALL')}
              >
                All ({summary.totalPdfs})
              </button>
              <button
                type="button"
                className={`pill-btn ${scopeFilter === 'NGA' ? 'active' : ''}`}
                onClick={() => setScopeFilter('NGA')}
              >
                National NGA ({summary.ngaPdfs})
              </button>
              <button
                type="button"
                className={`pill-btn ${scopeFilter === 'LGU' ? 'active' : ''}`}
                onClick={() => setScopeFilter('LGU')}
              >
                Local LGU ({summary.lguPdfs})
              </button>
            </div>

            <div className="search-box">
              <Search size={15} />
              <input
                type="text"
                placeholder="Filter by filename, year, volume, standard, or SHA-256..."
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
            </div>

            <button
              type="button"
              className="btn"
              onClick={() =>
                downloadCsv(
                  'coa_afr_source_documents_manifest.csv',
                  [
                    'id', 'scope', 'year', 'volume', 'filename', 'r2_url', 'pages', 'size_bytes', 'size_label',
                    'sha256', 'accounting_standard', 'extraction_method', 'spot_check_kind',
                    'spot_check_verified', 'spot_check_page', 'spot_check_anchor', 'coa_url',
                  ],
                  filteredDocs.map((d) => [
                    d.id, d.scope, d.year, d.volume, d.filename, buildR2Url(d.r2Key, data.defaultR2BaseUrl),
                    d.pages, d.sizeBytes, d.sizeLabel, d.sha256, d.accountingStandard, d.extractionMethod,
                    d.spotCheck.kind, d.spotCheck.verified ? 'true' : 'false', d.spotCheck.checkedPage,
                    d.spotCheck.anchorLabel ?? '', d.coaUrl,
                  ])
                )
              }
            >
              <Download size={14} /> Export Manifest CSV ({filteredDocs.length})
            </button>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Document &amp; Direct Verification</th>
                  <th>Scope</th>
                  <th>Year</th>
                  <th>Standard &amp; Parser</th>
                  <th className="num">Pages</th>
                  <th className="num">Size</th>
                  <th>SHA-256 Fingerprint</th>
                  <th className="num">COA Source</th>
                </tr>
              </thead>
              <tbody>
                {filteredDocs.map((doc) => {
                  const sc = doc.spotCheck;
                  const chipLabel =
                    sc.kind === 'record'
                      ? `RECORD VERIFIED (P.${sc.checkedPage})`
                      : sc.kind === 'scanned_errata'
                      ? `SCANNED ERRATA (${doc.pages} PP.)`
                      : `TEXT LAYER OK (P.${sc.checkedPage})`;
                  return (
                    <tr key={doc.id}>
                      <td style={{ maxWidth: 430 }}>
                        <div className="cell-primary">{doc.title}</div>
                        <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap', marginTop: 4 }}>
                          <code className="ed-code">{doc.filename}</code>
                          <span className={`ed-recon-chip ${sc.verified ? 'is-exact' : 'is-warn'}`}>
                            {chipLabel}
                          </span>
                        </div>
                        {sc.anchorLabel && (
                          <div className="cell-secondary" style={{ marginTop: 4, lineHeight: 1.4 }}>
                            {sc.kind === 'record' ? 'Spot-check: ' : ''}
                            {sc.anchorLabel}
                            {sc.matchedKeyword ? ` · matched "${sc.matchedKeyword}"` : ''}
                            {sc.matchedAmount ? ` & ${sc.matchedAmount}` : ''}
                          </div>
                        )}
                      </td>
                      <td>
                        <span className={`badge ${doc.scope === 'NGA' ? 'badge-nga' : 'badge-suc'}`}>
                          {doc.scope}
                        </span>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="ed-subyear-btn"
                          onClick={() => (doc.scope === 'NGA' ? onOpenNgaYear(doc.year) : onOpenLguYear(doc.year))}
                          title={`Open CY ${doc.year} ${doc.scope} report`}
                        >
                          CY {doc.year}
                        </button>
                      </td>
                      <td style={{ fontSize: 12.5 }}>
                        <div>
                          <strong>{doc.accountingStandard}</strong> · {doc.volume}
                        </div>
                        <div className="cell-secondary">{doc.extractionMethod}</div>
                      </td>
                      <td className="num mono">{fmtInt(doc.pages)}</td>
                      <td className="num mono">{doc.sizeLabel}</td>
                      <td>
                        <div className="ed-fingerprint">
                          <span className="ed-fingerprint-hash" title={doc.sha256}>
                            {doc.sha256.slice(0, 12)}…
                          </span>
                          <button
                            type="button"
                            className="ed-copy-btn"
                            title="Copy full SHA-256 checksum"
                            onClick={() => copyText(doc.id, doc.sha256)}
                          >
                            {copiedId === doc.id ? (
                              <>
                                <Check size={10} style={{ verticalAlign: -1 }} /> COPIED
                              </>
                            ) : (
                              <>
                                <Copy size={10} style={{ verticalAlign: -1 }} /> COPY
                              </>
                            )}
                          </button>
                        </div>
                      </td>
                      <td className="num">
                        <div className="ed-doc-actions">
                          <a
                            className="ed-doc-link"
                            href={buildR2Url(doc.r2Key, data.defaultR2BaseUrl)}
                            target="_blank"
                            rel="noreferrer"
                            title={`R2 object: ${doc.r2Key}`}
                          >
                            OPEN PDF <ExternalLink size={11} style={{ verticalAlign: -1 }} />
                          </a>
                          <a
                            className="ed-doc-link muted"
                            href={doc.coaUrl}
                            target="_blank"
                            rel="noreferrer"
                          >
                            COA PORTAL ↗
                          </a>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <details className="ed-details">
          <summary>+ DETAILS FOR ANALYSTS — REPRODUCE CHECKSUMS &amp; PROVENANCE AUDIT LOCALLY</summary>
          <div className="ed-details-body">
            <p style={{ marginTop: 0 }}>
              Page numbers cited across our databases (<code className="ed-code">source_page</code>) and spot-checks are{' '}
              <strong>1-based PDF page positions</strong> in the exact source files archived in{' '}
              <code className="ed-code">COA_NGA_AFR_1997-2025.zip</code> and{' '}
              <code className="ed-code">COA_LGU_AFR_2002-2025.zip</code>. Re-run the full cryptographic &amp; cross-foot audit anytime:
            </p>
            <pre className="ed-pre">{`# Run end-to-end provenance & integrity audit across all 100 PDFs, 19 CSVs, 2 SQLite DBs & Web JSONs
python3 scripts/build_sources_audit.py

# Inspect generated manifests
head -n 20 data/data_sources_manifest.csv
head -n 20 data/cross_check_audit.csv`}</pre>
          </div>
        </details>
      </section>

      {/* SECTION 2: STRUCTURED DOWNLOADS & WAREHOUSES */}
      <section id="downloads" className="ed-section">
        <div className="ed-section-head">
          <p className="ed-section-eyebrow">DATA DOWNLOADS &amp; ARTIFACTS</p>
          <h2 className="ed-section-title">
            Web JSON payloads, normalized CSVs, and SQLite warehouses
          </h2>
          <p className="ed-section-dek">
            Every chart, statement, and audit scorecard on <code className="ed-code">audits.bettergov.ph</code> reads
            from static JSON bundles compiled deterministically from the SQLite data warehouses. Download the JSON
            bundles directly or export any filtered table to CSV.
          </p>
        </div>

        <div className="ed-dl-grid">
          <div className="ed-dl-card">
            <h3>National (NGA) Web JSONs</h3>
            <p className="ed-dl-card-sub">
              Static JSON endpoints serving CY 1997–2025 Department statements, SAAODB, agencies &amp; audit findings.
            </p>
            <ul className="ed-dl-list">
              {data.downloads.ngaWebJson.map((f) => (
                <li key={f.name}>
                  <a href={f.localUrl} target="_blank" rel="noreferrer" title={f.description}>
                    {f.name}
                  </a>
                  <span className="ed-dl-kind">
                    {f.countLabel} · {f.sizeLabel}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="ed-dl-card">
            <h3>Local (LGU) Web JSONs</h3>
            <p className="ed-dl-card-sub">
              Static JSON endpoints serving CY 2002–2025 Provinces, Cities, Municipalities &amp; Barangay accounts.
            </p>
            <ul className="ed-dl-list">
              {data.downloads.lguWebJson.map((f) => (
                <li key={f.name}>
                  <a href={f.localUrl} target="_blank" rel="noreferrer" title={f.description}>
                    {f.name}
                  </a>
                  <span className="ed-dl-kind">
                    {f.countLabel} · {f.sizeLabel}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div className="ed-dl-card">
            <h3>Audit Manifest &amp; SQLite Warehouses</h3>
            <p className="ed-dl-card-sub">
              Full provenance JSON served below, plus local SQLite &amp; flat CSV exports generated by the pipeline.
            </p>
            <ul className="ed-dl-list">
              <li>
                <a href="/data/sources_methodology.json" target="_blank" rel="noreferrer">
                  sources_methodology.json
                </a>
                <span className="ed-dl-kind">{summary.totalChecks} CHECKS</span>
              </li>
              {data.downloads.warehouses.map((w) => (
                <li key={w.name}>
                  {w.r2Key ? (
                    <a
                      href={buildR2Url(w.r2Key, data.defaultR2BaseUrl)}
                      target="_blank"
                      rel="noreferrer"
                      title={w.description}
                    >
                      {w.name}
                    </a>
                  ) : (
                    <span className="mono" style={{ fontSize: 12, color: 'var(--ed-ink)' }} title={w.description}>
                      {w.name}
                    </span>
                  )}
                  <span className="ed-dl-kind">
                    {w.countLabel} · {w.sizeLabel}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* SECTION 3: CITATION & OPEN DATA LICENSE */}
      <section id="citation" className="ed-section">
        <div className="ed-section-head">
          <p className="ed-section-eyebrow">CITATION &amp; LICENSING</p>
          <h2 className="ed-section-title">How to cite &amp; reuse this dataset</h2>
        </div>

        <div className="ed-cite-box">
          <ol>
            <li>
              <strong>Primary Source:</strong> Commission on Audit (COA), Republic of the Philippines — Annual Financial
              Reports (National Government Agencies CY 1997–2025 &amp; Local Government Units CY 2002–2025).
            </li>
            <li>
              <strong>Processing &amp; Normalization:</strong> BetterGov.ph Civic Tech Open Data Archive (MIT License for
              extraction scripts and web explorer; public-domain government financial records).
            </li>
          </ol>
          <pre className="ed-pre" style={{ marginTop: 0, whiteSpace: 'pre-wrap' }}>{citationText}</pre>
          <div style={{ marginTop: 12 }}>
            <button
              type="button"
              className="btn"
              onClick={() => copyText('citation', citationText)}
            >
              {copiedId === 'citation' ? <Check size={14} /> : <Copy size={14} />}
              {copiedId === 'citation' ? 'Citation Copied' : 'Copy Citation'}
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}

import { ArrowRight, BookOpen, Building2, Code2, Database, Landmark, ShieldCheck } from 'lucide-react';

interface Props {
  onOpenNational: () => void;
  onOpenLgu: () => void;
  onOpenMethodology: () => void;
}

export function AboutTab({ onOpenNational, onOpenLgu, onOpenMethodology }: Props) {
  return (
    <div>
      <section className="ed-masthead" style={{ marginTop: 22 }}>
        <div className="ed-masthead-inner">
          <div className="ed-masthead-meta">
            <span>audits.bettergov.ph · Open Civic Public Finance Archive</span>
            <span>National (1997–2025) &amp; Local (2002–2025)</span>
          </div>
          <h1 className="ed-masthead-title">
            About the Philippine Public Audits Explorer
          </h1>
          <p className="ed-masthead-lede">
            An open-data civic initiative by BetterGov.ph making nearly three decades of Commission on Audit (COA)
            Annual Financial Reports searchable, downloadable, and machine-readable across both National Government
            Agencies (NGAs) and Local Government Units (LGUs).
          </p>
        </div>
      </section>

      <div className="grid-2" style={{ marginTop: 22 }}>
        <div className="card">
          <div className="card-header">
            <h2 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <Landmark size={17} color="#0b4fd9" />
              National Government Agencies (CY 1997–2025)
            </h2>
          </div>
          <div className="card-body" style={{ lineHeight: 1.7, color: 'var(--ed-ink-2)' }}>
            <p>
              Covers <strong>29 fiscal years</strong> reconstructed from <strong>53 official COA AFR PDFs</strong> across
              Pre-NGAS (1997–2001), NGAS (2002–2013), PPSAS (2014–2019), and IPSAS (2020–2025).
            </p>
            <ul>
              <li><strong>822,686</strong> department financial statement line items across Executive, Legislative, Judicial &amp; Constitutional offices</li>
              <li><strong>3,965</strong> Consolidated SAAODB budget-execution rows &amp; <strong>11,672</strong> agency balance sheet/revenue/expense schedule records (2016–2025)</li>
              <li><strong>2,601</strong> agency audit opinions, <strong>3,286</strong> audit findings &amp; observations, and <strong>1,137</strong> prior-year recommendation scorecards</li>
            </ul>
            <button type="button" className="btn btn-primary" onClick={onOpenNational} style={{ marginTop: 8 }}>
              Explore National Overview <ArrowRight size={14} />
            </button>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h2 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <Building2 size={17} color="#0b4fd9" />
              Local Government Units (CY 2002–2025)
            </h2>
          </div>
          <div className="card-body" style={{ lineHeight: 1.7, color: 'var(--ed-ink-2)' }}>
            <p>
              Covers <strong>24 fiscal years</strong> reconstructed from <strong>47 official COA LGU AFR volumes</strong> across
              all 18 Philippine regions, 82 provinces, 149 cities, 1,491+ municipalities, and aggregated Barangay accounts.
            </p>
            <ul>
              <li>Full longitudinal Balance Sheets, Statements of Financial Performance, and Cash Flows normalized to exact Philippine Pesos (₱)</li>
              <li>Enriched with <strong>PSA PSGC Q2 2024</strong> classifications and multi-census population metrics</li>
              <li>Historical audit opinions and region-level findings where published by COA (2008–2010, 2012, 2018–2025)</li>
            </ul>
            <button type="button" className="btn btn-primary" onClick={onOpenLgu} style={{ marginTop: 8 }}>
              Explore LGU Overview <ArrowRight size={14} />
            </button>
          </div>
        </div>
      </div>

      <div className="grid-2" style={{ marginTop: 22 }}>
        <div className="card">
          <div className="card-header">
            <h2 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <Database size={17} color="#006939" />
              Open Data, REST API &amp; MCP Server
            </h2>
          </div>
          <div className="card-body" style={{ lineHeight: 1.7, color: 'var(--ed-ink-2)' }}>
            <p>
              Every table visible in the explorer is exported directly from our reproducible SQLite/CSV pipelines
              and served as static JSON bundles alongside our public REST API and Model Context Protocol (MCP) interface.
            </p>
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginTop: 12 }}>
              <a className="btn" href="/docs" style={{ textDecoration: 'none' }}>
                <Code2 size={14} /> API &amp; MCP Docs (/docs)
              </a>
              <a className="btn" href="/api/v1/openapi.json" style={{ textDecoration: 'none' }}>
                OpenAPI 3.1 Spec
              </a>
              <button type="button" className="btn" onClick={onOpenMethodology}>
                <BookOpen size={14} /> Normalization Methodology
              </button>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <h2 className="card-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <ShieldCheck size={17} color="#0b4fd9" />
              Source Attribution &amp; Verification
            </h2>
          </div>
          <div className="card-body" style={{ lineHeight: 1.7, color: 'var(--ed-ink-2)' }}>
            <p>
              All financial figures, audit opinions, observations, and compliance tables originate from published
              Annual Financial Reports of the <strong>Commission on Audit (COA)</strong> of the Republic of the Philippines.
            </p>
            <p style={{ marginBottom: 0 }}>
              Figures are cross-checked programmatically against published PDF grand totals and section sub-totals.
              BetterGov.ph is an independent open-source civic technology project released under the MIT License and
              is not officially affiliated with the Commission on Audit.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

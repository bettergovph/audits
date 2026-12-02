/**
 * Human-readable REST API & MCP Documentation page at /docs.
 * Strictly static HTML template (no untrusted input interpolation).
 */

const DOCS_HTML = `<!doctype html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>API &amp; MCP Documentation — COA LGU Financial Statements | BetterGov.ph</title>
  <meta name="description" content="Public REST API (/api/v1) and stateless Streamable HTTP MCP server (/mcp) for 24 years of Philippine LGU financial statements (COA CY 2002–2025) on BetterGov.ph." />
  <link rel="icon" type="image/svg+xml" href="/logos/bettergov-emblem.svg" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Figtree:wght@600;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500;600&display=swap" rel="stylesheet" />
  <style>
    :root {
      --navy: #0b4fd9; --navy-2: #0a44bd; --ink-navy: #08286e; --tint: #e8efff;
      --paper: #ffffff; --paper-2: #f4f7fc; --rule: #dbe3ef; --rule-strong: #9fb2cc;
      --ink: #0c1b33; --ink-2: #2b3a55; --ink-3: #4b5b76;
    }
    * { box-sizing: border-box; }
    html, body { margin: 0; font-family: 'Inter', sans-serif; color: var(--ink); background: var(--paper); line-height: 1.6; overflow-x: clip; }
    a { color: var(--navy); text-decoration: none; }
    a:hover { text-decoration: underline; }
    header { position: sticky; top: 0; z-index: 30; background: var(--paper); border-bottom: 2px solid var(--ink-navy); }
    .wrap { max-width: 1120px; margin: 0 auto; padding: 0 24px; }
    .hdr-inner { position: relative; display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 14px 0; }
    .hdr-inner img { height: 34px; display: block; }
    .hdr-links { display: flex; gap: 18px; font-size: 13.5px; font-weight: 600; }
    .docs-mobile-nav { display: none; }
    .docs-mobile-nav > summary {
      list-style: none;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 40px;
      height: 40px;
      border: 1px solid var(--rule-strong);
      background: var(--paper);
      color: var(--ink-navy);
      cursor: pointer;
      user-select: none;
    }
    .docs-mobile-nav > summary::-webkit-details-marker { display: none; }
    .docs-mobile-nav[open] > summary { background: var(--tint); border-color: var(--navy); color: var(--navy); }
    .docs-mobile-links {
      position: absolute;
      left: -14px;
      right: -14px;
      top: 100%;
      background: var(--paper);
      border-top: 1px solid var(--rule);
      border-bottom: 2px solid var(--ink-navy);
      box-shadow: 0 12px 26px rgba(8, 40, 110, 0.18);
      display: flex;
      flex-direction: column;
      padding: 6px 0;
      z-index: 40;
    }
    .docs-mobile-links a {
      padding: 11px 18px;
      font-size: 14.5px;
      font-weight: 600;
      color: var(--ink-2);
      border-left: 4px solid transparent;
    }
    .docs-mobile-links a:hover { background: var(--tint); color: var(--navy); border-left-color: var(--navy); text-decoration: none; }
    .hero { background: var(--navy-2); color: #fff; padding: 38px 0 34px; border-bottom: 1px solid var(--ink-navy); }
    .eyebrow { font-family: 'JetBrains Mono', monospace; font-size: 11px; letter-spacing: 0.14em; text-transform: uppercase; opacity: 0.82; }
    h1 { font-family: 'Figtree', sans-serif; font-size: clamp(24px, 3.6vw, 38px); margin: 10px 0; line-height: 1.1; }
    .lede { max-width: 780px; font-size: 15px; opacity: 0.9; margin: 0; }
    main { padding: 32px 0 60px; }
    .callout { background: var(--paper-2); border: 1px solid var(--rule-strong); border-left: 4px solid var(--navy); padding: 14px 18px; margin-bottom: 28px; font-size: 13.5px; color: var(--ink-2); }
    h2 { font-family: 'Figtree', sans-serif; font-size: 22px; margin: 34px 0 10px; padding-bottom: 8px; border-bottom: 1px solid var(--rule); }
    h3 { font-family: 'Figtree', sans-serif; font-size: 16px; margin: 20px 0 8px; }
    code { font-family: 'JetBrains Mono', monospace; font-size: 12.5px; background: var(--paper-2); border: 1px solid var(--rule); padding: 1px 5px; color: var(--ink-navy); overflow-wrap: anywhere; }
    pre { margin: 10px 0 18px; padding: 14px 16px; background: #0c1b33; color: #f4f7fc; font-family: 'JetBrains Mono', monospace; font-size: 12.5px; overflow-x: auto; max-width: 100%; line-height: 1.55; }
    table { width: 100%; border-collapse: collapse; margin: 14px 0 24px; font-size: 13.5px; }
    th { text-align: left; padding: 10px 12px; font-family: 'JetBrains Mono', monospace; font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.12em; background: var(--paper-2); border-bottom: 1px solid var(--rule-strong); }
    td { padding: 10px 12px; border-bottom: 1px solid var(--rule); vertical-align: top; color: var(--ink-2); overflow-wrap: anywhere; }
    .method { display: inline-block; font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 700; padding: 2px 6px; background: var(--tint); color: var(--ink-navy); border: 1px solid #9bb8f5; }
    .cards { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; margin: 18px 0 28px; }
    .card { border: 1px solid var(--rule-strong); padding: 16px 18px; background: var(--paper); min-width: 0; }
    .card strong { display: block; font-family: 'JetBrains Mono', monospace; font-size: 11px; text-transform: uppercase; letter-spacing: 0.12em; color: var(--navy); margin-bottom: 6px; }
    @media (max-width: 720px) {
      .wrap { padding: 0 14px; }
      .hdr-inner { padding: 10px 0; }
      .hdr-inner img { height: 30px; }
      .hdr-links { display: none; }
      .docs-mobile-nav { display: block; }
      .hero { padding: 24px 0 22px; }
      .lede { font-size: 14px; }
      main { padding: 22px 0 44px; }
      .cards { grid-template-columns: 1fr; }
      table, thead, tbody, tr, th, td { display: block; }
      thead { display: none; }
      tr { border-bottom: 2px solid var(--rule-strong); padding: 8px 0; }
      td { border: none; padding: 4px 0; }
    }
  </style>
</head>
<body>
  <header>
    <div class="wrap hdr-inner">
      <a href="/"><img src="/logos/bettergov-primary.png" alt="BetterGov.ph" /></a>
      <nav class="hdr-links">
        <a href="/">Explorer</a>
        <a href="/lgus">Directory</a>
        <a href="/regions">Regions</a>
        <a href="/api/v1">API Index</a>
        <a href="/api/v1/openapi.json">OpenAPI 3.1</a>
      </nav>
      <details class="docs-mobile-nav">
        <summary aria-label="Toggle navigation menu">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="square" aria-hidden="true">
            <line x1="3" y1="6" x2="21" y2="6" />
            <line x1="3" y1="12" x2="21" y2="12" />
            <line x1="3" y1="18" x2="21" y2="18" />
          </svg>
        </summary>
        <nav class="docs-mobile-links" aria-label="Mobile navigation">
          <a href="/">Explorer</a>
          <a href="/lgus">Directory</a>
          <a href="/regions">Regions</a>
          <a href="/api/v1">API Index</a>
          <a href="/api/v1/openapi.json">OpenAPI 3.1</a>
        </nav>
      </details>
    </div>
  </header>

  <section class="hero">
    <div class="wrap">
      <div class="eyebrow">BETTERGOV.PH · PUBLIC REST API &amp; MCP SERVER</div>
      <h1>COA LGU Financial Statements API &amp; MCP</h1>
      <p class="lede">
        Public, read-only, CORS-open REST API (<code>/api/v1</code>) and stateless Streamable HTTP MCP server (<code>/mcp</code>) over 24 years of Commission on Audit (COA) Annual Financial Reports on Philippine Local Governments (CY 2002–2025).
      </p>
    </div>
  </section>

  <main class="wrap">
    <div class="callout">
      <strong>24-Year Normalization &amp; PSGC Enrichment:</strong>
      Covers <strong>1,927 unified Provinces, Cities, and Municipalities</strong> across NGAS (2002–2014), PPSAS (2015–2019), and IPSAS (2020–2025), including granular 2002–2007 sub-accounts, Barangay aggregates (2010–2025), COA audit opinions, and PSA PSGC Q2 2024 populations. All monetary values are normalized to exact Philippine Pesos (PHP).
    </div>

    <div class="cards">
      <div class="card">
        <strong>REST API Base</strong>
        <a href="/api/v1"><code>/api/v1</code></a>
      </div>
      <div class="card">
        <strong>MCP Endpoint (Streamable HTTP)</strong>
        <code>/mcp</code>
      </div>
      <div class="card">
        <strong>OpenAPI 3.1 Spec</strong>
        <a href="/api/v1/openapi.json"><code>/api/v1/openapi.json</code></a>
      </div>
    </div>

    <h2 id="mcp">1. Connect via MCP (AI Agents)</h2>
    <p>Stateless Streamable HTTP transport (JSON-RPC 2.0 over <code>POST /mcp</code>). No API key required.</p>

    <h3>Claude Code / CLI</h3>
    <pre>claude mcp add --transport http ph-lgu-financials https://lgu-audit.bettergov.ph/mcp</pre>

    <h3>Claude Desktop / Cursor / MCP Client Config</h3>
    <pre>{
  "mcpServers": {
    "ph-lgu-financials": {
      "url": "https://lgu-audit.bettergov.ph/mcp"
    }
  }
}</pre>

    <h3>Available MCP Tools (9)</h3>
    <table>
      <thead>
        <tr><th>Tool</th><th>Purpose</th></tr>
      </thead>
      <tbody>
        <tr><td><code>search_lgus</code></td><td>Search, filter, and sort 1,927 unified LGUs by name, province, region, PSGC code, tier, income class, or latest audit opinion.</td></tr>
        <tr><td><code>get_lgu</code></td><td>Full 24-year financial dossier, reconstructed Balance Sheet / Performance / Cash Flows (with 2002–2007 sub-accounts), Barangay aggregates, COA opinions with itemized CY 2017–2025 findings, and per-capita peer benchmarks.</td></tr>
        <tr><td><code>compare_lgus</code></td><td>Side-by-side 24-year comparison of 2–5 LGUs (total PHP or per-resident).</td></tr>
        <tr><td><code>get_overview</code></td><td>National 24-year trends by tier, 18-region summaries, audit opinion trends, and FY 2025 leaders.</td></tr>
        <tr><td><code>get_regions</code></td><td>Summary metrics, FY 2025 Unmodified opinion rates, and 24-year series for all 18 regions.</td></tr>
        <tr><td><code>get_region</code></td><td>Single region 24-year tier breakdown and constituent LGU roster.</td></tr>
        <tr><td><code>get_year_summary</code></td><td>Single-year nationwide snapshot (CY 2002–2025) with LGU and optional Barangay rows.</td></tr>
        <tr><td><code>get_audit_opinions</code></td><td>Audit opinion distribution over time and filterable LGU opinion list.</td></tr>
        <tr><td><code>get_sources_and_r2</code></td><td>Accounting era guide, PSA PSGC Q2 2024 match coverage, and Cloudflare R2 archive links.</td></tr>
      </tbody>
    </table>

    <h2 id="api">2. REST API Endpoints (<code>/api/v1</code>)</h2>
    <table>
      <thead>
        <tr><th>Endpoint</th><th>Description</th></tr>
      </thead>
      <tbody>
        <tr>
          <td><span class="method">GET</span> <a href="/api/v1/lgus?limit=10"><code>/api/v1/lgus</code></a></td>
          <td>Search &amp; paginate 1,927 LGUs. Params: <code>q</code>, <code>type</code>, <code>region</code>, <code>province</code>, <code>income_class</code>, <code>opinion</code>, <code>sort</code>, <code>order</code>, <code>limit</code>, <code>offset</code>. Alias: <code>/api/v1/directory</code>.</td>
        </tr>
        <tr>
          <td><span class="method">GET</span> <a href="/api/v1/lgus/city-malabon?year=2025"><code>/api/v1/lgus/{slug_or_psgc}</code></a></td>
          <td>24-year financial dossier &amp; reconstructed statements (Balance Sheet, Income, Cash Flow, Barangays, Opinions + itemized CY 2017–2025 COA findings, Per Capita). Optional: <code>?year=2006</code> for expanded 2002–2007 line items.</td>
        </tr>
        <tr>
          <td><span class="method">GET</span> <a href="/api/v1/compare?slugs=city-makati,city-cebu-cebu"><code>/api/v1/compare</code></a></td>
          <td>Compare 2–5 LGUs side-by-side. Params: <code>slugs</code>, <code>year</code>, <code>metric</code> (<code>assets</code>, <code>revenue</code>, <code>expenses</code>, <code>equity</code>, <code>surplus</code>, <code>assets_per_capita</code>, <code>revenue_per_capita</code>).</td>
        </tr>
        <tr>
          <td><span class="method">GET</span> <a href="/api/v1/overview"><code>/api/v1/overview</code></a></td>
          <td>Macro 24-year national overview, regional summaries, opinion trends, and FY 2025 top LGUs.</td>
        </tr>
        <tr>
          <td><span class="method">GET</span> <a href="/api/v1/regions"><code>/api/v1/regions</code></a></td>
          <td>All 18 Philippine regions summary &amp; 24-year regional series.</td>
        </tr>
        <tr>
          <td><span class="method">GET</span> <a href="/api/v1/regions/NCR"><code>/api/v1/regions/{code}</code></a></td>
          <td>Single region 24-year tier series and filtered LGU roster (<code>?type=&amp;limit=&amp;offset=</code>).</td>
        </tr>
        <tr>
          <td><span class="method">GET</span> <a href="/api/v1/years"><code>/api/v1/years</code></a></td>
          <td>List all 24 fiscal year summaries (CY 2002–2025).</td>
        </tr>
        <tr>
          <td><span class="method">GET</span> <a href="/api/v1/years/2025?limit=10"><code>/api/v1/years/{year}</code></a></td>
          <td>Single-year nationwide snapshot + LGU &amp; optional Barangay tables (<code>?type=&amp;region=&amp;q=&amp;include_barangays=true</code>).</td>
        </tr>
        <tr>
          <td><span class="method">GET</span> <a href="/api/v1/opinions?opinion=Qualified&amp;limit=10"><code>/api/v1/opinions</code></a></td>
          <td>National COA audit opinion trends (2008–2025), CY 2017–2025 findings category summary, and filterable LGU opinion list.</td>
        </tr>
        <tr>
          <td><span class="method">GET</span> <a href="/api/v1/sources"><code>/api/v1/sources</code></a></td>
          <td>Accounting standards timeline, PSA PSGC enrichment coverage, and Cloudflare R2 CSV/SQLite URLs.</td>
        </tr>
      </tbody>
    </table>
  </main>
</body>
</html>`;

export function handleDocs(request: Request): Response {
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    return new Response('Method Not Allowed', {
      status: 405,
      headers: { Allow: 'GET, HEAD', 'X-Content-Type-Options': 'nosniff' },
    });
  }
  return new Response(DOCS_HTML, {
    status: 200,
    headers: {
      'Content-Type': 'text/html; charset=utf-8',
      'Cache-Control': 'public, max-age=300',
      'X-Content-Type-Options': 'nosniff',
      'X-Frame-Options': 'DENY',
      'Referrer-Policy': 'strict-origin-when-cross-origin',
      'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
    },
  });
}

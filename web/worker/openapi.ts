/**
 * OpenAPI 3.1.0 specification for BetterGov.ph LGU Financial Statements API (/api/v1)
 */

export const OPENAPI_SPEC = {
  openapi: '3.1.0',
  info: {
    title: 'BetterGov.ph — Philippine LGU Financial Statements API (COA CY 2002–2025)',
    version: '1.0.0',
    description:
      'Public, read-only, CORS-open REST API over 24 years of Commission on Audit (COA) Annual Financial Reports on Local Governments (CY 2002–2025). Covers 1,927 unified Provinces, Cities, and Municipalities across 18 Philippine regions, including reconstructed financial statements, 2002–2007 sub-accounts, Barangay aggregates (2010–2025), COA audit opinions (2008–2010, 2012, 2018–2025), and PSA PSGC Q2 2024 classifications & census populations. All monetary values are normalized to exact Philippine Pesos (PHP).',
    license: {
      name: 'MIT',
    },
  },
  servers: [
    {
      url: 'https://lgu-audit.bettergov.ph',
      description: 'Production (Cloudflare Workers)',
    },
  ],
  paths: {
    '/api/v1': {
      get: {
        summary: 'API discovery index',
        description: 'Returns available endpoints, OpenAPI spec URL, stateless MCP endpoint, and Cloudflare R2 archive URLs.',
        responses: { '200': { description: 'Discovery index JSON' } },
      },
    },
    '/api/v1/openapi.json': {
      get: {
        summary: 'OpenAPI 3.1.0 specification',
        responses: { '200': { description: 'OpenAPI JSON document' } },
      },
    },
    '/api/v1/overview': {
      get: {
        summary: 'Macro 24-year overview (CY 2002–2025)',
        description: 'Returns national yearly rollups by LGU tier, 18-region summaries, audit opinion trajectories, FY 2025 highlights, and peer medians.',
        responses: { '200': { description: 'Macro overview envelope' } },
      },
    },
    '/api/v1/lgus': {
      get: {
        summary: 'Search & filter all 1,927 unified Philippine LGUs (Aliases: /api/v1/directory)',
        parameters: [
          { name: 'q', in: 'query', schema: { type: 'string' }, description: 'Multi-word search across LGU name, province, region, or PSGC code' },
          { name: 'type', in: 'query', schema: { type: 'string', enum: ['province', 'city', 'municipality'] } },
          { name: 'region', in: 'query', schema: { type: 'string' }, description: 'Canonical region code (NCR, CAR, R01–R13, NIR, BARMM)' },
          { name: 'province', in: 'query', schema: { type: 'string' }, description: 'Province substring filter' },
          { name: 'income_class', in: 'query', schema: { type: 'string' }, description: 'PSA income class filter (1st–6th)' },
          { name: 'opinion', in: 'query', schema: { type: 'string', enum: ['Unmodified', 'Qualified', 'Adverse', 'Disclaimer', 'Not Audited'] } },
          { name: 'sort', in: 'query', schema: { type: 'string', enum: ['assets', 'revenue', 'pop', 'assets_per_capita', 'cagr', 'years', 'name'], default: 'assets' } },
          { name: 'order', in: 'query', schema: { type: 'string', enum: ['desc', 'asc'] } },
          { name: 'limit', in: 'query', schema: { type: 'integer', minimum: 1, maximum: 200, default: 25 } },
          { name: 'offset', in: 'query', schema: { type: 'integer', minimum: 0, default: 0 } },
        ],
        responses: { '200': { description: 'Paginated LGU directory results' } },
      },
    },
    '/api/v1/lgus/{slug}': {
      get: {
        summary: 'Single LGU 24-year financial dossier & reconstructed statements (Alias: /api/v1/directory/{slug})',
        description: 'Look up any Province, City, or Municipality by slug (e.g. city-makati) or 10-digit PSGC code. Returns full 2002–2025 financials, reconstructed Balance Sheet / Performance / Cash Flows with YoY deltas, 2002–2007 sub-accounts, Barangay aggregates, COA Audit Opinions with itemized CY 2017–2025 audit findings/reasons, per-capita ratios, and peer median benchmarks.',
        parameters: [
          { name: 'slug', in: 'path', required: true, schema: { type: 'string' }, example: 'city-makati' },
          { name: 'year', in: 'query', schema: { type: 'integer', minimum: 2002, maximum: 2025 }, description: 'Fiscal year to spotlight in selectedStatement (defaults to latest submitted year)' },
        ],
        responses: {
          '200': { description: 'LGU 24-year financial dossier' },
          '400': { description: 'Invalid slug or year parameter' },
          '404': { description: 'LGU not found' },
        },
      },
    },
    '/api/v1/compare': {
      get: {
        summary: 'Compare 2 to 5 LGUs side-by-side (CY 2002–2025)',
        parameters: [
          { name: 'slugs', in: 'query', required: true, schema: { type: 'string' }, description: 'Comma-separated list of 2–5 LGU slugs or PSGC codes (e.g. city-makati,city-cebu-cebu)' },
          { name: 'year', in: 'query', schema: { type: 'integer', minimum: 2002, maximum: 2025 }, description: 'Reference comparison year (defaults to 2025)' },
          { name: 'metric', in: 'query', schema: { type: 'string', enum: ['assets', 'revenue', 'expenses', 'equity', 'surplus', 'assets_per_capita', 'revenue_per_capita'], default: 'assets' } },
        ],
        responses: {
          '200': { description: 'Aligned multi-year comparison series and latest summary' },
          '400': { description: 'Invalid slugs or metric parameter' },
        },
      },
    },
    '/api/v1/regions': {
      get: {
        summary: 'All 18 Philippine regions summary & 24-year series',
        responses: { '200': { description: '18-region overview' } },
      },
    },
    '/api/v1/regions/{code}': {
      get: {
        summary: 'Single region 24-year breakdown & LGU roster',
        parameters: [
          { name: 'code', in: 'path', required: true, schema: { type: 'string' }, example: 'NCR' },
          { name: 'type', in: 'query', schema: { type: 'string', enum: ['province', 'city', 'municipality'] } },
          { name: 'limit', in: 'query', schema: { type: 'integer', minimum: 1, maximum: 500, default: 100 } },
          { name: 'offset', in: 'query', schema: { type: 'integer', minimum: 0, default: 0 } },
        ],
        responses: {
          '200': { description: 'Regional time series and constituent LGUs' },
          '404': { description: 'Region not found' },
        },
      },
    },
    '/api/v1/years': {
      get: {
        summary: 'List all 24 fiscal year summaries (CY 2002–2025)',
        responses: { '200': { description: 'Annual national summaries across tiers' } },
      },
    },
    '/api/v1/years/{year}': {
      get: {
        summary: 'Single-year nationwide snapshot (LGUs + Barangay aggregates)',
        parameters: [
          { name: 'year', in: 'path', required: true, schema: { type: 'integer', minimum: 2002, maximum: 2025 } },
          { name: 'type', in: 'query', schema: { type: 'string', enum: ['province', 'city', 'municipality'] } },
          { name: 'region', in: 'query', schema: { type: 'string' } },
          { name: 'q', in: 'query', schema: { type: 'string' } },
          { name: 'include_barangays', in: 'query', schema: { type: 'boolean', default: false } },
          { name: 'limit', in: 'query', schema: { type: 'integer', minimum: 1, maximum: 200, default: 50 } },
          { name: 'offset', in: 'query', schema: { type: 'integer', minimum: 0, default: 0 } },
        ],
        responses: {
          '200': { description: 'Year summary and paginated LGU rows' },
          '400': { description: 'Invalid year or filter parameter' },
        },
      },
    },
    '/api/v1/opinions': {
      get: {
        summary: 'COA Audit Opinions & Findings Summary across CY 2008–2010, 2012, and 2017–2025',
        parameters: [
          { name: 'opinion', in: 'query', schema: { type: 'string', enum: ['Unmodified', 'Qualified', 'Adverse', 'Disclaimer', 'Not Audited'] } },
          { name: 'type', in: 'query', schema: { type: 'string', enum: ['province', 'city', 'municipality'] } },
          { name: 'region', in: 'query', schema: { type: 'string' } },
          { name: 'q', in: 'query', schema: { type: 'string' } },
          { name: 'limit', in: 'query', schema: { type: 'integer', minimum: 1, maximum: 200, default: 50 } },
          { name: 'offset', in: 'query', schema: { type: 'integer', minimum: 0, default: 0 } },
        ],
        responses: { '200': { description: 'Opinion distribution trends and matching LGUs' } },
      },
    },
    '/api/v1/sources': {
      get: {
        summary: 'Data provenance, Cloudflare R2 archive paths & PSA PSGC enrichment coverage',
        responses: { '200': { description: 'Sources and reconciliation metadata' } },
      },
    },
  },
} as const;

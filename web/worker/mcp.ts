/**
 * Stateless Streamable HTTP MCP (Model Context Protocol) server at /mcp.
 *
 * Mirrors salaries.bettergov.ph/mcp & budget.bettergov.ph/mcp:
 *   - Every JSON-RPC 2.0 message arrives via POST and returns application/json.
 *   - GET/DELETE return 405 Method Not Allowed per Streamable HTTP stateless spec.
 *   - Every tool delegates to worker/api.ts so REST API and MCP tool outputs never drift.
 */

import {
  ApiError,
  CORS_HEADERS,
  COVERAGE_DISCLAIMER,
  compareLgus,
  getAuditOpinions,
  getLgu,
  getOverview,
  getRegion,
  getRegions,
  getSourcesAndR2,
  getYearSummary,
  preflight,
  searchLgus,
  type Env,
} from './api';

const SERVER_INFO = {
  name: 'ph-lgu-financials',
  title: 'Philippine LGU Financial Statements (COA CY 2002–2025)',
  version: '1.0.0',
};

const PROTOCOL_VERSIONS = ['2025-06-18', '2025-03-26', '2024-11-05'];
const LATEST_PROTOCOL = PROTOCOL_VERSIONS[0];

const INSTRUCTIONS = `Read-only Philippine Local Government Unit (LGU) Financial Statements warehouse from the Commission on Audit (COA) Annual Financial Reports, covering 24 fiscal years (CY 2002–2025), published by BetterGov.ph.

COVERAGE SUMMARY:
${COVERAGE_DISCLAIMER}

Tools:
- search_lgus: Find any Province, City, or Municipality among 1,927 unified LGUs by name, province, region, PSGC code, income class, or latest audit opinion. Returns slugs for get_lgu / compare_lgus.
- get_lgu: Get full 24-year financial dossier, reconstructed Statement of Financial Position / Performance / Cash Flows (with expanded 2002–2007 sub-accounts), Barangay aggregates (2010–2025), COA audit opinions, per-capita figures, and peer benchmarks.
- compare_lgus: Side-by-side 24-year comparison of 2–5 LGUs (total or per-capita PHP).
- get_overview, get_regions, get_region, get_year_summary, get_audit_opinions, get_sources_and_r2.

Always clarify whether figures come from NGAS (2002–2014), PPSAS (2015–2019), or IPSAS (2020–2025, where net subsidies are reported separately from operating revenue).`;

interface ToolDef {
  name: string;
  title: string;
  description: string;
  inputSchema: Record<string, unknown>;
}

const TOOLS: ToolDef[] = [
  {
    name: 'search_lgus',
    title: 'Search Philippine Provinces, Cities & Municipalities',
    description:
      'Search, filter, and sort 1,927 unified Philippine LGUs across CY 2002–2025 by name, province, region, PSGC code, LGU tier, income class, or latest audit opinion. Returns slugs to pass to get_lgu or compare_lgus.',
    inputSchema: {
      type: 'object',
      properties: {
        q: { type: 'string', description: 'Search text matched against LGU name, province, region, or PSGC code' },
        type: { type: 'string', enum: ['province', 'city', 'municipality'] },
        region: { type: 'string', description: 'Region code (e.g. NCR, CAR, R01–R13, NIR, BARMM)' },
        province: { type: 'string', description: 'Optional province name filter' },
        income_class: { type: 'string', description: 'PSA income class (1st–6th)' },
        opinion: { type: 'string', enum: ['Unmodified', 'Qualified', 'Adverse', 'Disclaimer', 'Not Audited'] },
        sort: { type: 'string', enum: ['assets', 'revenue', 'pop', 'assets_per_capita', 'cagr', 'years', 'name'], default: 'assets' },
        order: { type: 'string', enum: ['desc', 'asc'] },
        limit: { type: 'integer', minimum: 1, maximum: 200, default: 25 },
        offset: { type: 'integer', minimum: 0, default: 0 },
      },
    },
  },
  {
    name: 'get_lgu',
    title: 'Get LGU 24-Year Financial Dossier & Reconstructed Statements',
    description:
      'Retrieve full 24-year financials (2002–2025), reconstructed Balance Sheet, Income/Performance, Cash Flows (including expanded 2002–2007 sub-accounts), Barangay aggregates (2010–2025), COA audit opinions with itemized CY 2017–2025 findings/reasons, per-capita ratios, and peer median benchmarks for one LGU by slug or PSGC code.',
    inputSchema: {
      type: 'object',
      required: ['slug'],
      properties: {
        slug: { type: 'string', description: 'LGU slug (e.g. city-makati, province-cebu) or 10-digit PSGC code' },
        year: { type: 'integer', minimum: 2002, maximum: 2025, description: 'Fiscal year to spotlight in reconstructed_statement' },
      },
    },
  },
  {
    name: 'compare_lgus',
    title: 'Compare 2 to 5 LGUs Across 24 Years (2002–2025)',
    description:
      'Compare 2–5 Provinces, Cities, or Municipalities side-by-side over 2002–2025 on Assets, Revenue, Expenses, Equity, Surplus, Assets per Capita, or Revenue per Capita.',
    inputSchema: {
      type: 'object',
      required: ['slugs'],
      properties: {
        slugs: { type: 'string', description: 'Comma-separated 2–5 LGU slugs or PSGC codes (e.g. city-makati,city-cebu-cebu,city-davao)' },
        year: { type: 'integer', minimum: 2002, maximum: 2025, default: 2025 },
        metric: {
          type: 'string',
          enum: ['assets', 'revenue', 'expenses', 'equity', 'surplus', 'assets_per_capita', 'revenue_per_capita'],
          default: 'assets',
        },
      },
    },
  },
  {
    name: 'get_overview',
    title: 'Get Macro 24-Year National LGU Overview (2002–2025)',
    description:
      'Get combined national LGU Balance Sheet & Performance totals across 2002–2025 by tier, 18-region summaries, audit opinion trajectory, FY 2025 highlights, and peer benchmarks.',
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'get_regions',
    title: 'List All 18 Philippine Regions & 24-Year Totals',
    description: 'Get summary statistics, FY 2025 unmodified opinion rates, and 24-year time series for all 18 Philippine regions.',
    inputSchema: { type: 'object', properties: {} },
  },
  {
    name: 'get_region',
    title: 'Get Single Region 24-Year Breakdown & LGU Roster',
    description: 'Get 24-year tier series (provinces, cities, municipalities) and ranked constituent LGUs for one region.',
    inputSchema: {
      type: 'object',
      required: ['code'],
      properties: {
        code: { type: 'string', description: 'Region code (NCR, CAR, R01–R13, NIR, BARMM)' },
        type: { type: 'string', enum: ['province', 'city', 'municipality'] },
        limit: { type: 'integer', minimum: 1, maximum: 500, default: 100 },
        offset: { type: 'integer', minimum: 0, default: 0 },
      },
    },
  },
  {
    name: 'get_year_summary',
    title: 'Get Nationwide Snapshot for One Fiscal Year (2002–2025)',
    description:
      'Get national totals and paginated LGU + optional Barangay aggregate tables for any single fiscal year from CY 2002 to CY 2025.',
    inputSchema: {
      type: 'object',
      required: ['year'],
      properties: {
        year: { type: 'integer', minimum: 2002, maximum: 2025 },
        type: { type: 'string', enum: ['province', 'city', 'municipality'] },
        region: { type: 'string', description: 'Optional region filter (e.g. NCR, R04A)' },
        q: { type: 'string', description: 'Optional LGU or province name filter' },
        include_barangays: { type: 'boolean', default: false },
        limit: { type: 'integer', minimum: 1, maximum: 200, default: 50 },
        offset: { type: 'integer', minimum: 0, default: 0 },
      },
    },
  },
  {
    name: 'get_audit_opinions',
    title: 'Get COA LGU Audit Opinions & Findings Summary (2008–2010, 2012, 2017–2025)',
    description:
      'Get national audit opinion breakdown across audited years, itemized COA audit findings category summary (CY 2017–2025), FY 2025 regional Unmodified rates, and filterable LGU opinion listings.',
    inputSchema: {
      type: 'object',
      properties: {
        opinion: { type: 'string', enum: ['Unmodified', 'Qualified', 'Adverse', 'Disclaimer', 'Not Audited'] },
        type: { type: 'string', enum: ['province', 'city', 'municipality'] },
        region: { type: 'string' },
        q: { type: 'string' },
        limit: { type: 'integer', minimum: 1, maximum: 200, default: 50 },
        offset: { type: 'integer', minimum: 0, default: 0 },
      },
    },
  },
  {
    name: 'get_sources_and_r2',
    title: 'Get COA Sources, Accounting Eras, PSGC Coverage & R2 URLs',
    description:
      'Get accounting era documentation (NGAS, PPSAS, IPSAS), PSA PSGC Q2 2024 match coverage, and direct Cloudflare R2 links to CSVs and SQLite warehouse.',
    inputSchema: { type: 'object', properties: {} },
  },
];

interface RpcMessage {
  jsonrpc?: string;
  id?: string | number | null;
  method?: string;
  params?: Record<string, unknown>;
}

function rpcResult(id: string | number | null | undefined, result: unknown) {
  return { jsonrpc: '2.0', id: id ?? null, result };
}

function rpcError(id: string | number | null | undefined, code: number, message: string) {
  return { jsonrpc: '2.0', id: id ?? null, error: { code, message } };
}

async function callTool(env: Env, origin: string, params: Record<string, unknown>) {
  const name = String(params?.name ?? '');
  const args = (params?.arguments ?? {}) as Record<string, unknown>;

  let data: unknown;
  switch (name) {
    case 'search_lgus':
      data = await searchLgus(env, origin, {
        q: args.q as string | undefined,
        type: args.type as string | undefined,
        region: args.region as string | undefined,
        province: args.province as string | undefined,
        income_class: args.income_class as string | undefined,
        opinion: args.opinion as string | undefined,
        sort: args.sort as string | undefined,
        order: args.order as string | undefined,
        limit: args.limit as number | string | undefined,
        offset: args.offset as number | string | undefined,
      });
      break;
    case 'get_lgu':
      data = await getLgu(env, origin, String(args.slug ?? ''), args.year as number | string | null);
      break;
    case 'compare_lgus':
      data = await compareLgus(
        env,
        origin,
        String(args.slugs ?? ''),
        args.year as number | string | null,
        args.metric as string | undefined
      );
      break;
    case 'get_overview':
      data = await getOverview(env, origin);
      break;
    case 'get_regions':
      data = await getRegions(env, origin);
      break;
    case 'get_region':
      data = await getRegion(env, origin, String(args.code ?? ''), {
        type: args.type as string | undefined,
        limit: args.limit as number | string | undefined,
        offset: args.offset as number | string | undefined,
      });
      break;
    case 'get_year_summary':
      data = await getYearSummary(env, origin, args.year as number | string, {
        type: args.type as string | undefined,
        region: args.region as string | undefined,
        q: args.q as string | undefined,
        include_barangays: args.include_barangays as boolean | string | undefined,
        limit: args.limit as number | string | undefined,
        offset: args.offset as number | string | undefined,
      });
      break;
    case 'get_audit_opinions':
      data = await getAuditOpinions(env, origin, {
        opinion: args.opinion as string | undefined,
        type: args.type as string | undefined,
        region: args.region as string | undefined,
        q: args.q as string | undefined,
        limit: args.limit as number | string | undefined,
        offset: args.offset as number | string | undefined,
      });
      break;
    case 'get_sources_and_r2':
      data = await getSourcesAndR2(env, origin);
      break;
    default:
      throw new ApiError(400, 'unknown_tool', `Unknown tool: ${name}`);
  }

  return {
    content: [{ type: 'text', text: JSON.stringify(data, null, 2) }],
    structuredContent: data,
  };
}

async function handleMessage(env: Env, origin: string, msg: RpcMessage): Promise<object | null> {
  if (!msg || typeof msg !== 'object' || msg.jsonrpc !== '2.0' || typeof msg.method !== 'string') {
    return rpcError(msg?.id, -32600, 'Invalid Request: expected JSON-RPC 2.0 object with method');
  }

  const { id, method } = msg;
  const params = (msg.params ?? {}) as Record<string, unknown>;
  const isNotification = id === undefined;

  switch (method) {
    case 'initialize': {
      const requested = String(params.protocolVersion ?? LATEST_PROTOCOL);
      const protocolVersion = PROTOCOL_VERSIONS.includes(requested) ? requested : LATEST_PROTOCOL;
      return rpcResult(id, {
        protocolVersion,
        capabilities: {
          tools: { listChanged: false },
        },
        serverInfo: SERVER_INFO,
        instructions: INSTRUCTIONS,
      });
    }
    case 'notifications/initialized':
    case 'notifications/cancelled':
      return null;
    case 'ping':
      return isNotification ? null : rpcResult(id, {});
    case 'tools/list':
      return rpcResult(id, {
        tools: TOOLS.map(({ name, title, description, inputSchema }) => ({
          name,
          title,
          description,
          inputSchema,
        })),
      });
    case 'tools/call': {
      if (isNotification) return null;
      try {
        return rpcResult(id, await callTool(env, origin, params));
      } catch (e) {
        const msgText = e instanceof ApiError ? e.message : 'Tool execution failed.';
        return rpcError(id, -32602, msgText);
      }
    }
    default:
      if (isNotification) return null;
      return rpcError(id, -32601, `Method not found: ${method}`);
  }
}

const JSON_HEADERS = {
  ...CORS_HEADERS,
  'Content-Type': 'application/json',
  'X-Content-Type-Options': 'nosniff',
};

export async function handleMcp(request: Request, env: Env): Promise<Response> {
  if (request.method === 'OPTIONS') return preflight();

  if (request.method !== 'POST') {
    return Response.json(
      {
        jsonrpc: '2.0',
        id: null,
        error: {
          code: -32000,
          message: 'This MCP server is stateless — send JSON-RPC messages via POST',
        },
      },
      { status: 405, headers: { ...CORS_HEADERS, Allow: 'POST, OPTIONS', 'X-Content-Type-Options': 'nosniff' } }
    );
  }

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return Response.json(rpcError(null, -32700, 'Parse error: body is not valid JSON'), {
      status: 400,
      headers: JSON_HEADERS,
    });
  }

  const origin = new URL(request.url).origin;
  const messages: RpcMessage[] = Array.isArray(body) ? body : [body as RpcMessage];
  if (messages.length === 0 || messages.length > 20) {
    return Response.json(rpcError(null, -32600, 'Invalid Request: batch must contain 1–20 messages'), {
      status: 400,
      headers: JSON_HEADERS,
    });
  }

  const responses = (
    await Promise.all(messages.map((m) => handleMessage(env, origin, m)))
  ).filter((r): r is object => r !== null);

  if (responses.length === 0) {
    return new Response(null, { status: 202, headers: CORS_HEADERS });
  }

  const payload = Array.isArray(body) ? responses : responses[0];
  return Response.json(payload, { headers: JSON_HEADERS });
}

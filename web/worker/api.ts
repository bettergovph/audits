/**
 * Public read-only REST API (v1) for Philippine LGU Financial Statements
 * (Commission on Audit Annual Financial Reports, CY 2002–2025).
 *
 * Follows BetterGov.ph API conventions (mirrors salaries.bettergov.ph & budget.bettergov.ph):
 *   - Envelope: { meta: {...}, data: ... }
 *   - Errors:   { error: "<slug>", message } with matching HTTP status
 *   - CORS:     Access-Control-Allow-Origin: * on every response
 *   - Amounts:  Exact Philippine Pesos (PHP)
 *
 * The MCP server (worker/mcp.ts) delegates to these exact same exported functions
 * so REST API and MCP tool responses never drift apart.
 */

import { OPENAPI_SPEC } from './openapi';

export interface AssetsFetcher {
  fetch(request: Request | string): Promise<Response>;
}

export interface Env {
  ASSETS: AssetsFetcher;
}

export const SITE_ORIGIN = 'https://audits.bettergov.ph';
export const R2_ORIGIN = 'https://audits-assets.bettergov.ph';
export const MIN_YEAR = 2002;
export const MAX_YEAR = 2025;

const SAFE_SLUG_RE = /^[a-z0-9][a-z0-9-]{0,100}$/;
const SAFE_PSGC_RE = /^\d{9,10}$/;
const SAFE_REGION_RE = /^(?:NCR|CAR|NIR|BARMM|R0[1-9]|R1[0-3]|R04A|R04B)$/;
const VALID_TYPES = new Set(['province', 'city', 'municipality']);
const VALID_OPINIONS = new Set(['Unmodified', 'Qualified', 'Adverse', 'Disclaimer', 'Not Audited']);
const VALID_SORTS = new Set(['assets', 'revenue', 'pop', 'assets_per_capita', 'cagr', 'years', 'name']);
const VALID_METRICS = new Set([
  'assets',
  'revenue',
  'expenses',
  'equity',
  'surplus',
  'assets_per_capita',
  'revenue_per_capita',
]);

export const COVERAGE_DISCLAIMER =
  'Covers 1,927 unified Philippine Provinces, Cities, and Municipalities across 24 fiscal years (CY 2002–2025) from COA Annual Financial Reports, enriched with PSA PSGC Q2 2024 classifications and 2015/2020/2024 census populations. Accounting standards span NGAS (2002–2014), PPSAS (2015–2019), and IPSAS (2020–2025). All monetary figures are normalized to exact Philippine Pesos (PHP).';

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

// TODO(security): Public civic open-data API — intentionally unauthenticated and
// CORS-open (*) for read-only public COA LGU records, matching salaries.bettergov.ph.
// Edge rate limiting should be enforced via Cloudflare WAF/Rate Limiting rules.
export const CORS_HEADERS: Record<string, string> = {
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type, Authorization, Mcp-Session-Id, MCP-Protocol-Version, Last-Event-ID',
  'Access-Control-Expose-Headers': 'Mcp-Session-Id',
  'Access-Control-Max-Age': '86400',
};

export function preflight(): Response {
  return new Response(null, { status: 204, headers: CORS_HEADERS });
}

function ok(body: unknown, cacheSeconds = 300): Response {
  return Response.json(body, {
    headers: {
      ...CORS_HEADERS,
      'Cache-Control': `public, max-age=${cacheSeconds}, s-maxage=3600`,
      'X-Content-Type-Options': 'nosniff',
    },
  });
}

export function apiErrorResponse(e: unknown): Response {
  const err =
    e instanceof ApiError
      ? e
      : new ApiError(500, 'query_failed', 'An unexpected error occurred while serving this request.');
  return Response.json(
    { error: err.code, message: err.message },
    {
      status: err.status,
      headers: {
        ...CORS_HEADERS,
        'X-Content-Type-Options': 'nosniff',
      },
    }
  );
}

// ---------------------------------------------------------------------------
// Asset Types & Edge Caches
// ---------------------------------------------------------------------------

interface DirectoryRow {
  lguId: number;
  slug: string;
  type: 'province' | 'city' | 'municipality';
  name: string;
  province: string;
  region: string;
  psgc: string | null;
  incomeClass: string | null;
  cityClass: string | null;
  islandGroup: string | null;
  pop: number | null;
  latestYear: number;
  latestAssets: number | null;
  latestLiabilities: number | null;
  latestEquity: number | null;
  latestRevenue: number | null;
  latestExpenses: number | null;
  latestSurplus: number | null;
  latestOpinion: string | null;
  yearsCount: number;
  assetsCagr: number | null;
  latestFindingsCount: number;
}

interface AuditFindingItem {
  cat: string;
  text: string;
  amt: number | null;
  pg?: number;
}

type RegionFindingsBundle = Record<string, Record<string, AuditFindingItem[]>>;

interface RawDirectoryPayload {
  columns: string[];
  rows: unknown[][];
}

interface OverviewPayload {
  years: number[];
  latestYear: number;
  entityCount: number;
  nationalByYear: Array<Record<string, unknown> & { year: number; std: string }>;
  regionsMeta: Array<{
    code: string;
    name: string;
    shortName: string;
    islandGroup: string;
    latestLguCount: number;
    latestAssets: number;
    latestRevenue: number;
    latestEquity: number;
    unmodifiedRate2025: number;
  }>;
  regionalByYear: Record<string, Array<Record<string, unknown> & { year: number }>>;
  opinionsByYear: Array<Record<string, unknown> & { year: number; total: number }>;
  findingsSummary?: Record<string, unknown>;
  peerBenchmarks: Record<string, { count: number; medianAssetsPc: number; medianRevPc: number; medianDebtRatio: number }>;
  highlights: Record<string, unknown[]>;
}

interface FinRecord {
  fy: number;
  lguType: string;
  repReg: string;
  std: string;
  unit: string;
  revInclTransfers: number;
  submitted: number;
  assets: number | null;
  liabilities: number | null;
  equity: number | null;
  revenue: number | null;
  expenses: number | null;
  subsidies: number | null;
  nonOp: number | null;
  surplus: number | null;
  cashBeg: number | null;
  netCf: number | null;
  cashEnd: number | null;
  eqDiff: number | null;
  surDiff: number | null;
  cashDiff: number | null;
  sourceFile: string;
  sourcePage: number;
}

interface LguDossier {
  meta: {
    lguId: number;
    slug: string;
    type: 'province' | 'city' | 'municipality';
    name: string;
    province: string;
    region: string;
    psgc: string | null;
    corrCode: string | null;
    incomeClass: string | null;
    cityClass: string | null;
    islandGroup: string | null;
    pop2015: number | null;
    pop2020: number | null;
    pop2024: number | null;
  };
  financials: FinRecord[];
  historicalItems: Record<string, Record<string, number | null>>;
  barangays: Array<Record<string, number | null> & { fy: number }>;
  opinions: Array<{
    fy: number;
    opinion: string;
    rawOpinion: string;
    sourceFile: string;
    sourcePage: number;
    findings?: AuditFindingItem[];
  }>;
}

interface RegionBundle {
  region: OverviewPayload['regionsMeta'][number];
  byYear: Array<Record<string, unknown> & { year: number }>;
  byTierYear: Record<string, Array<Record<string, unknown> & { year: number }>>;
  lgus: Record<string, LguDossier>;
}

interface RawYearPayload {
  year: number;
  summary: Record<string, unknown>;
  lgus: unknown[][];
  barangays: unknown[][];
}

let cachedOverview: OverviewPayload | null = null;
let cachedDirRows: DirectoryRow[] | null = null;
let cachedBySlug: Map<string, DirectoryRow> | null = null;
let cachedByPsgc: Map<string, DirectoryRow> | null = null;
const regionCache = new Map<string, RegionBundle>();
const findingsCache = new Map<string, RegionFindingsBundle>();
const yearCache = new Map<number, RawYearPayload>();

async function fetchJsonAsset<T>(env: Env, origin: string, assetPath: string): Promise<T> {
  const res = await env.ASSETS.fetch(new Request(`${origin}${assetPath}`));
  if (!res.ok) {
    throw new ApiError(500, 'asset_unavailable', `Dataset asset ${assetPath} could not be loaded.`);
  }
  return (await res.json()) as T;
}

async function loadOverviewData(env: Env, origin: string): Promise<OverviewPayload> {
  if (cachedOverview) return cachedOverview;
  cachedOverview = await fetchJsonAsset<OverviewPayload>(env, origin, '/data/overview.json');
  return cachedOverview;
}

async function loadDirectory(env: Env, origin: string): Promise<DirectoryRow[]> {
  if (cachedDirRows) return cachedDirRows;
  const raw = await fetchJsonAsset<RawDirectoryPayload>(env, origin, '/data/directory.json');
  const rows: DirectoryRow[] = raw.rows.map((r) => ({
    lguId: Number(r[0]),
    slug: String(r[1]),
    type: String(r[2]) as DirectoryRow['type'],
    name: String(r[3] ?? ''),
    province: String(r[4] ?? ''),
    region: String(r[5] ?? ''),
    psgc: r[6] ? String(r[6]) : null,
    incomeClass: r[7] ? String(r[7]) : null,
    cityClass: r[8] ? String(r[8]) : null,
    islandGroup: r[9] ? String(r[9]) : null,
    pop: r[10] === null || r[10] === undefined ? null : Number(r[10]),
    latestYear: Number(r[11] ?? MAX_YEAR),
    latestAssets: r[12] === null || r[12] === undefined ? null : Number(r[12]),
    latestLiabilities: r[13] === null || r[13] === undefined ? null : Number(r[13]),
    latestEquity: r[14] === null || r[14] === undefined ? null : Number(r[14]),
    latestRevenue: r[15] === null || r[15] === undefined ? null : Number(r[15]),
    latestExpenses: r[16] === null || r[16] === undefined ? null : Number(r[16]),
    latestSurplus: r[17] === null || r[17] === undefined ? null : Number(r[17]),
    latestOpinion: r[18] ? String(r[18]) : null,
    yearsCount: Number(r[19] ?? 1),
    assetsCagr: r[20] === null || r[20] === undefined ? null : Number(r[20]),
    latestFindingsCount: r[21] === null || r[21] === undefined ? 0 : Number(r[21]),
  }));
  cachedDirRows = rows;
  cachedBySlug = new Map(rows.map((r) => [r.slug, r]));
  cachedByPsgc = new Map();
  for (const r of rows) {
    if (r.psgc) cachedByPsgc.set(r.psgc, r);
  }
  return rows;
}

async function loadRegionBundle(env: Env, origin: string, code: string): Promise<RegionBundle> {
  const clean = code.trim().toUpperCase();
  if (!SAFE_REGION_RE.test(clean)) {
    throw new ApiError(400, 'invalid_region', 'Invalid region code. Expected e.g. NCR, CAR, R01–R13, NIR, BARMM.');
  }
  const hit = regionCache.get(clean);
  if (hit) return hit;
  if (regionCache.size >= 3) {
    const oldest = regionCache.keys().next().value;
    if (oldest !== undefined) regionCache.delete(oldest);
  }
  const bundle = await fetchJsonAsset<RegionBundle>(env, origin, `/data/regions/${clean}.json`);
  regionCache.set(clean, bundle);
  return bundle;
}

async function loadRegionFindings(env: Env, origin: string, code: string): Promise<RegionFindingsBundle> {
  const clean = code.trim().toUpperCase();
  if (!SAFE_REGION_RE.test(clean)) return {};
  const hit = findingsCache.get(clean);
  if (hit) return hit;
  try {
    const res = await env.ASSETS.fetch(new Request(`${origin}/data/findings/${clean}.json`));
    if (!res.ok) return {};
    const bundle = (await res.json()) as RegionFindingsBundle;
    if (findingsCache.size >= 3) {
      const oldest = findingsCache.keys().next().value;
      if (oldest !== undefined) findingsCache.delete(oldest);
    }
    findingsCache.set(clean, bundle);
    return bundle;
  } catch {
    return {};
  }
}

async function loadYearBundle(env: Env, origin: string, year: number): Promise<RawYearPayload> {
  const hit = yearCache.get(year);
  if (hit) return hit;
  if (yearCache.size >= 2) {
    const oldest = yearCache.keys().next().value;
    if (oldest !== undefined) yearCache.delete(oldest);
  }
  const bundle = await fetchJsonAsset<RawYearPayload>(env, origin, `/data/years/${year}.json`);
  yearCache.set(year, bundle);
  return bundle;
}

// ---------------------------------------------------------------------------
// Query Parameter Validators
// ---------------------------------------------------------------------------

function parseBoundedInt(raw: unknown, fallback: number, min: number, max: number, name: string): number {
  if (raw === undefined || raw === null || raw === '') return fallback;
  const n = Number(raw);
  if (!Number.isInteger(n) || n < min || n > max) {
    throw new ApiError(400, 'invalid_parameter', `Parameter "${name}" must be an integer between ${min} and ${max}.`);
  }
  return n;
}

function parseOptionalYear(raw: unknown): number | null {
  if (raw === undefined || raw === null || raw === '') return null;
  return parseBoundedInt(raw, MAX_YEAR, MIN_YEAR, MAX_YEAR, 'year');
}

function parseBool(raw: unknown, fallback = false): boolean {
  if (raw === undefined || raw === null || raw === '') return fallback;
  if (raw === true || raw === 'true' || raw === '1') return true;
  if (raw === false || raw === 'false' || raw === '0') return false;
  throw new ApiError(400, 'invalid_parameter', 'Boolean parameter must be true or false.');
}

function parseOptionalEnum(raw: unknown, allowed: Set<string>, name: string): string | null {
  if (raw === undefined || raw === null || raw === '') return null;
  const s = String(raw).trim();
  if (!allowed.has(s)) {
    throw new ApiError(400, 'invalid_parameter', `Invalid "${name}". Allowed: ${[...allowed].join(', ')}.`);
  }
  return s;
}

function getRefPopulation(meta: LguDossier['meta'], fy: number): number | null {
  if (fy <= 2017) return meta.pop2015 ?? meta.pop2020 ?? meta.pop2024;
  if (fy <= 2022) return meta.pop2020 ?? meta.pop2024 ?? meta.pop2015;
  return meta.pop2024 ?? meta.pop2020 ?? meta.pop2015;
}

function enrichDirectorySummary(d: DirectoryRow) {
  const assetsPerCapita = d.pop && d.pop > 0 && d.latestAssets !== null ? Number((d.latestAssets / d.pop).toFixed(2)) : null;
  const revenuePerCapita = d.pop && d.pop > 0 && d.latestRevenue !== null ? Number((d.latestRevenue / d.pop).toFixed(2)) : null;
  return {
    slug: d.slug,
    type: d.type,
    name: d.name,
    province: d.province || null,
    region: d.region,
    psgc_code: d.psgc,
    income_class: d.incomeClass,
    city_class: d.cityClass,
    island_group: d.islandGroup,
    population_ref: d.pop,
    latest_year: d.latestYear,
    latest_assets_php: d.latestAssets,
    latest_liabilities_php: d.latestLiabilities,
    latest_equity_php: d.latestEquity,
    latest_revenue_php: d.latestRevenue,
    latest_expenses_php: d.latestExpenses,
    latest_surplus_php: d.latestSurplus,
    assets_per_capita_php: assetsPerCapita,
    revenue_per_capita_php: revenuePerCapita,
    latest_opinion: d.latestOpinion,
    latest_findings_count: d.latestFindingsCount,
    years_reported: d.yearsCount,
    assets_cagr_pct: d.assetsCagr,
    url: `${SITE_ORIGIN}/lgu/${d.slug}`,
  };
}

// ---------------------------------------------------------------------------
// Shared Exported Query Functions (used by both REST API and MCP Server)
// ---------------------------------------------------------------------------

export async function searchLgus(
  env: Env,
  origin: string,
  opts: {
    q?: string;
    type?: string;
    region?: string;
    province?: string;
    income_class?: string;
    opinion?: string;
    sort?: string;
    order?: string;
    limit?: number | string;
    offset?: number | string;
  }
) {
  const rows = await loadDirectory(env, origin);

  const lguType = parseOptionalEnum(opts.type, VALID_TYPES, 'type');
  const opFilter = parseOptionalEnum(opts.opinion, VALID_OPINIONS, 'opinion');
  let regFilter: string | null = null;
  if (opts.region) {
    regFilter = opts.region.trim().toUpperCase();
    if (!SAFE_REGION_RE.test(regFilter)) {
      throw new ApiError(400, 'invalid_region', 'Invalid region code.');
    }
  }
  const provFilter = opts.province ? opts.province.trim().toLowerCase() : null;
  const incFilter = opts.income_class ? opts.income_class.trim().toLowerCase() : null;
  const qTokens = (opts.q ?? '')
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 8);

  const sort = parseOptionalEnum(opts.sort ?? 'assets', VALID_SORTS, 'sort') ?? 'assets';
  const order = opts.order === 'asc' || opts.order === 'desc' ? opts.order : sort === 'name' ? 'asc' : 'desc';
  const limit = parseBoundedInt(opts.limit, 25, 1, 200, 'limit');
  const offset = parseBoundedInt(opts.offset, 0, 0, 10000, 'offset');

  const filtered = rows.filter((d) => {
    if (lguType && d.type !== lguType) return false;
    if (regFilter && d.region !== regFilter) return false;
    if (provFilter && !d.province.toLowerCase().includes(provFilter)) return false;
    if (incFilter && !(d.incomeClass ?? '').toLowerCase().includes(incFilter)) return false;
    if (opFilter && d.latestOpinion !== opFilter) return false;
    if (qTokens.length > 0) {
      const hay = `${d.name} ${d.province} ${d.region} ${d.psgc ?? ''}`.toLowerCase();
      if (!qTokens.every((t) => hay.includes(t))) return false;
    }
    return true;
  });

  const getMetric = (d: DirectoryRow): number | string => {
    switch (sort) {
      case 'name':
        return d.name;
      case 'revenue':
        return d.latestRevenue ?? -1;
      case 'pop':
        return d.pop ?? -1;
      case 'assets_per_capita':
        return d.pop && d.pop > 0 && d.latestAssets !== null ? d.latestAssets / d.pop : -1;
      case 'cagr':
        return d.assetsCagr ?? -999;
      case 'years':
        return d.yearsCount;
      default:
        return d.latestAssets ?? -1;
    }
  };

  filtered.sort((a, b) => {
    const av = getMetric(a);
    const bv = getMetric(b);
    if (typeof av === 'string' && typeof bv === 'string') {
      return order === 'asc' ? av.localeCompare(bv) : bv.localeCompare(av);
    }
    return order === 'asc' ? Number(av) - Number(bv) : Number(bv) - Number(av);
  });

  const page = filtered.slice(offset, offset + limit).map(enrichDirectorySummary);
  return {
    meta: {
      total: filtered.length,
      limit,
      offset,
      sort,
      order,
      filters: {
        q: opts.q ?? null,
        type: lguType,
        region: regFilter,
        province: opts.province ?? null,
        income_class: opts.income_class ?? null,
        opinion: opFilter,
      },
      source: 'COA LGU AFR (2002–2025) & PSA PSGC Q2 2024',
    },
    data: page,
  };
}

async function resolveDirectoryEntry(env: Env, origin: string, slugOrPsgc: string): Promise<DirectoryRow> {
  await loadDirectory(env, origin);
  const clean = slugOrPsgc.trim();
  // Check PSGC first: an all-digit code also matches SAFE_SLUG_RE.
  if (SAFE_PSGC_RE.test(clean)) {
    const hit = cachedByPsgc?.get(clean) ?? cachedByPsgc?.get(clean.padStart(10, '0'));
    if (hit) return hit;
  } else if (SAFE_SLUG_RE.test(clean)) {
    const hit = cachedBySlug?.get(clean);
    if (hit) return hit;
  } else {
    throw new ApiError(400, 'invalid_identifier', 'Identifier must be a valid LGU slug (e.g. city-makati) or 10-digit PSGC code.');
  }
  throw new ApiError(404, 'lgu_not_found', `No LGU found matching "${clean}". Use /api/v1/lgus to search.`);
}

export async function getLgu(env: Env, origin: string, slugOrPsgc: string, yearParam?: number | string | null) {
  const dirEntry = await resolveDirectoryEntry(env, origin, slugOrPsgc);
  const reqYear = parseOptionalYear(yearParam);
  const [overview, regionBundle, regionFindings] = await Promise.all([
    loadOverviewData(env, origin),
    loadRegionBundle(env, origin, dirEntry.region),
    loadRegionFindings(env, origin, dirEntry.region),
  ]);

  const dossier = regionBundle.lgus[dirEntry.slug];
  if (!dossier) {
    throw new ApiError(404, 'lgu_not_found', `Dossier unavailable for "${dirEntry.slug}".`);
  }

  const slugFindings = regionFindings[dirEntry.slug] ?? {};
  const enrichedOpinions = dossier.opinions.map((op) => ({
    ...op,
    findings: slugFindings[String(op.fy)] ?? [],
  }));

  const fins = dossier.financials;
  const finByYr = new Map(fins.map((f) => [f.fy, f]));
  const latestSub = [...fins].reverse().find((f) => f.submitted === 1) ?? fins[fins.length - 1];
  const spotYear = reqYear ?? latestSub.fy;
  const activeFin = finByYr.get(spotYear);
  if (!activeFin) {
    throw new ApiError(
      404,
      'year_not_reported',
      `${dossier.meta.name} has no financial profile in CY ${spotYear}. Available years: ${fins.map((f) => f.fy).join(', ')}.`
    );
  }
  const prevFin = finByYr.get(spotYear - 1) ?? null;
  const activeHist = dossier.historicalItems[String(spotYear)] ?? null;
  const opByYr = new Map(enrichedOpinions.map((o) => [o.fy, o]));
  const activeOpinion = opByYr.get(spotYear) ?? null;
  const latestOpWithFindings = [...enrichedOpinions].reverse().find((o) => o.findings.length > 0) ?? null;
  const totalFindingsCount = enrichedOpinions.reduce((acc, o) => acc + o.findings.length, 0);

  const spotPop = getRefPopulation(dossier.meta, spotYear);
  const icClean = (dossier.meta.incomeClass ?? 'All').replace(/\*$/, '').trim() || 'All';
  const bench =
    overview.peerBenchmarks[`${dossier.meta.type}:${icClean}`] ??
    overview.peerBenchmarks[`${dossier.meta.type}:All`] ??
    null;

  const pctDelta = (curr: number | null, prev: number | null): number | null => {
    if (curr === null || prev === null || prev === 0) return null;
    return Number((((curr - prev) / Math.abs(prev)) * 100).toFixed(2));
  };

  return {
    meta: {
      slug: dossier.meta.slug,
      url: `${SITE_ORIGIN}/lgu/${dossier.meta.slug}`,
      inspected_year: spotYear,
      years_available: fins.map((f) => f.fy),
      source_file: activeFin.sourceFile,
      source_page: activeFin.sourcePage,
      disclaimer: COVERAGE_DISCLAIMER,
    },
    data: {
      profile: {
        ...dossier.meta,
        assets_cagr_pct: dirEntry.assetsCagr,
      },
      reconstructed_statement: {
        fiscal_year: activeFin.fy,
        accounting_standard: activeFin.std,
        reported_unit: activeFin.unit,
        revenue_includes_transfers: activeFin.revInclTransfers === 1,
        has_submitted_fs: activeFin.submitted === 1,
        statement_of_financial_position: {
          assets_php: activeFin.assets,
          liabilities_php: activeFin.liabilities,
          equity_php: activeFin.equity,
          assets_yoy_pct: pctDelta(activeFin.assets, prevFin?.assets ?? null),
          equity_yoy_pct: pctDelta(activeFin.equity, prevFin?.equity ?? null),
          line_items_2002_2007: activeHist
            ? {
                cash_php: activeHist.cash,
                receivables_php: activeHist.receivables,
                inventories_php: activeHist.inventories,
                total_current_assets_php: activeHist.totalCurrentAssets,
                investments_php: activeHist.investments,
                ppe_php: activeHist.ppe,
                other_assets_php: activeHist.otherAssets,
                current_liabilities_php: activeHist.currentLiab,
                long_term_liabilities_php: activeHist.ltLiab,
                deferred_credits_php: activeHist.deferredCredits,
              }
            : null,
        },
        statement_of_financial_performance: {
          revenue_php: activeFin.revenue,
          expenses_php: activeFin.expenses,
          net_financial_assistance_subsidy_php: activeFin.subsidies,
          net_other_non_operating_income_php: activeFin.nonOp,
          surplus_deficit_php: activeFin.surplus,
          revenue_yoy_pct: pctDelta(activeFin.revenue, prevFin?.revenue ?? null),
          surplus_yoy_pct: pctDelta(activeFin.surplus, prevFin?.surplus ?? null),
          line_items_2002_2007: activeHist
            ? {
                ira_php: activeHist.ira,
                property_tax_php: activeHist.propertyTax,
                other_local_taxes_php: activeHist.otherLocalTaxes,
                service_business_income_php: activeHist.serviceBusinessIncome,
                personal_services_php: activeHist.personalServices,
                mooe_php: activeHist.mooe,
                financial_expenses_php: activeHist.finExpenses,
                subsidies_from_php: activeHist.subsidiesFrom,
                subsidies_to_php: activeHist.subsidiesTo,
              }
            : null,
        },
        statement_of_cash_flows: {
          cash_beginning_php: activeFin.cashBeg,
          net_cash_flow_php: activeFin.netCf,
          cash_ending_php: activeFin.cashEnd,
          line_items_2003_2007: activeHist
            ? {
                cash_operating_net_php: activeHist.cashOp,
                cash_investing_net_php: activeHist.cashInv,
                cash_financing_net_php: activeHist.cashFin,
              }
            : null,
        },
        equation_checks: {
          equity_check_diff_php: activeFin.eqDiff,
          surplus_check_diff_php: activeFin.surDiff,
          cash_check_diff_php: activeFin.cashDiff,
        },
        audit_opinion: activeOpinion,
      },
      per_capita_metrics: {
        reference_population: spotPop,
        assets_per_capita_php: spotPop && activeFin.assets !== null ? Number((activeFin.assets / spotPop).toFixed(2)) : null,
        revenue_per_capita_php: spotPop && activeFin.revenue !== null ? Number((activeFin.revenue / spotPop).toFixed(2)) : null,
        expenses_per_capita_php: spotPop && activeFin.expenses !== null ? Number((activeFin.expenses / spotPop).toFixed(2)) : null,
        debt_to_assets_pct:
          activeFin.assets && activeFin.liabilities !== null
            ? Number(((activeFin.liabilities / activeFin.assets) * 100).toFixed(2))
            : null,
        peer_benchmark_group: `${dossier.meta.type}:${icClean}`,
        peer_benchmark: bench,
      },
      timeline_financials: fins,
      barangay_aggregates: dossier.barangays,
      audit_opinions: enrichedOpinions,
      audit_findings_summary: {
        total_findings: totalFindingsCount,
        years_with_findings: enrichedOpinions.filter((o) => o.findings.length > 0).map((o) => o.fy),
        latest_year_with_findings: latestOpWithFindings?.fy ?? null,
        latest_findings: latestOpWithFindings?.findings ?? [],
      },
    },
  };
}

export async function compareLgus(
  env: Env,
  origin: string,
  slugsParam: string,
  yearParam?: number | string | null,
  metricParam?: string | null
) {
  const rawList = slugsParam
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
  if (rawList.length < 2 || rawList.length > 5) {
    throw new ApiError(400, 'invalid_parameter', 'Provide between 2 and 5 comma-separated LGU slugs or PSGC codes.');
  }

  const metric = parseOptionalEnum(metricParam ?? 'assets', VALID_METRICS, 'metric') ?? 'assets';
  const refYear = parseBoundedInt(yearParam, MAX_YEAR, MIN_YEAR, MAX_YEAR, 'year');

  const resolved: DirectoryRow[] = [];
  const seen = new Set<string>();
  for (const item of rawList) {
    const entry = await resolveDirectoryEntry(env, origin, item);
    if (!seen.has(entry.slug)) {
      seen.add(entry.slug);
      resolved.push(entry);
    }
  }

  const dossiers = await Promise.all(
    resolved.map(async (d) => {
      const rb = await loadRegionBundle(env, origin, d.region);
      return rb.lgus[d.slug];
    })
  );

  const seriesByYear: Array<Record<string, unknown>> = [];
  for (let fy = MIN_YEAR; fy <= MAX_YEAR; fy++) {
    const pt: Record<string, unknown> = { year: fy };
    let hasAny = false;
    for (const d of dossiers) {
      if (!d) continue;
      const f = d.financials.find((x) => x.fy === fy);
      if (!f) {
        pt[d.meta.slug] = null;
        continue;
      }
      hasAny = true;
      const pop = getRefPopulation(d.meta, fy);
      let val: number | null = null;
      switch (metric) {
        case 'assets':
          val = f.assets;
          break;
        case 'revenue':
          val = f.revenue;
          break;
        case 'expenses':
          val = f.expenses;
          break;
        case 'equity':
          val = f.equity;
          break;
        case 'surplus':
          val = f.surplus;
          break;
        case 'assets_per_capita':
          val = pop && f.assets !== null ? Number((f.assets / pop).toFixed(2)) : null;
          break;
        case 'revenue_per_capita':
          val = pop && f.revenue !== null ? Number((f.revenue / pop).toFixed(2)) : null;
          break;
      }
      pt[d.meta.slug] = val;
    }
    if (hasAny) seriesByYear.push(pt);
  }

  const summaries = dossiers.map((d, idx) => {
    const dir = resolved[idx];
    const f = d?.financials.find((x) => x.fy === refYear) ?? d?.financials[d.financials.length - 1];
    const pop = d ? getRefPopulation(d.meta, f?.fy ?? refYear) : null;
    return {
      slug: dir.slug,
      name: dir.name,
      type: dir.type,
      province: dir.province || null,
      region: dir.region,
      income_class: dir.incomeClass,
      population_ref: pop,
      snapshot_year: f?.fy ?? null,
      assets_php: f?.assets ?? null,
      revenue_php: f?.revenue ?? null,
      expenses_php: f?.expenses ?? null,
      surplus_php: f?.surplus ?? null,
      assets_per_capita_php: pop && f?.assets ? Number((f.assets / pop).toFixed(2)) : null,
      revenue_per_capita_php: pop && f?.revenue ? Number((f.revenue / pop).toFixed(2)) : null,
      assets_cagr_pct: dir.assetsCagr,
      latest_opinion: dir.latestOpinion,
    };
  });

  return {
    meta: {
      metric,
      reference_year: refYear,
      compared_count: summaries.length,
    },
    data: {
      summaries,
      series_by_year: seriesByYear,
    },
  };
}

export async function getOverview(env: Env, origin: string) {
  const ov = await loadOverviewData(env, origin);
  return {
    meta: {
      years: ov.years,
      latest_year: ov.latestYear,
      entity_count: ov.entityCount,
      disclaimer: COVERAGE_DISCLAIMER,
    },
    data: ov,
  };
}

export async function getRegions(env: Env, origin: string) {
  const ov = await loadOverviewData(env, origin);
  return {
    meta: {
      region_count: ov.regionsMeta.length,
      latest_year: ov.latestYear,
    },
    data: {
      regions: ov.regionsMeta,
      regional_series: ov.regionalByYear,
    },
  };
}

export async function getRegion(
  env: Env,
  origin: string,
  code: string,
  opts: { type?: string; limit?: number | string; offset?: number | string } = {}
) {
  const rb = await loadRegionBundle(env, origin, code);
  const typeFilter = parseOptionalEnum(opts.type, VALID_TYPES, 'type');
  const limit = parseBoundedInt(opts.limit, 100, 1, 500, 'limit');
  const offset = parseBoundedInt(opts.offset, 0, 0, 5000, 'offset');

  const lgusList = Object.values(rb.lgus)
    .filter((d) => !typeFilter || d.meta.type === typeFilter)
    .map((d) => {
      const last = [...d.financials].reverse().find((f) => f.submitted === 1) ?? d.financials[d.financials.length - 1];
      const lastOp = d.opinions.length > 0 ? d.opinions[d.opinions.length - 1] : null;
      return {
        slug: d.meta.slug,
        type: d.meta.type,
        name: d.meta.name,
        province: d.meta.province || null,
        psgc_code: d.meta.psgc,
        income_class: d.meta.incomeClass,
        city_class: d.meta.cityClass,
        pop_2024: d.meta.pop2024 ?? d.meta.pop2020,
        latest_year: last?.fy,
        latest_assets_php: last?.assets ?? null,
        latest_revenue_php: last?.revenue ?? null,
        latest_surplus_php: last?.surplus ?? null,
        latest_opinion: lastOp?.opinion ?? null,
        years_reported: d.financials.length,
        url: `${SITE_ORIGIN}/lgu/${d.meta.slug}`,
      };
    })
    .sort((a, b) => (b.latest_assets_php ?? -1) - (a.latest_assets_php ?? -1));

  return {
    meta: {
      region_code: rb.region.code,
      total_lgus_matching: lgusList.length,
      limit,
      offset,
    },
    data: {
      region: rb.region,
      yearly_totals: rb.byYear,
      yearly_by_tier: rb.byTierYear,
      lgus: lgusList.slice(offset, offset + limit),
    },
  };
}

export async function getYears(env: Env, origin: string) {
  const ov = await loadOverviewData(env, origin);
  return {
    meta: { total_years: ov.years.length },
    data: ov.nationalByYear,
  };
}

export async function getYearSummary(
  env: Env,
  origin: string,
  yearRaw: number | string,
  opts: {
    type?: string;
    region?: string;
    q?: string;
    include_barangays?: boolean | string;
    limit?: number | string;
    offset?: number | string;
  } = {}
) {
  const year = parseBoundedInt(yearRaw, MAX_YEAR, MIN_YEAR, MAX_YEAR, 'year');
  const yb = await loadYearBundle(env, origin, year);
  const typeFilter = parseOptionalEnum(opts.type, VALID_TYPES, 'type');
  let regFilter: string | null = null;
  if (opts.region) {
    regFilter = opts.region.trim().toUpperCase();
    if (!SAFE_REGION_RE.test(regFilter)) {
      throw new ApiError(400, 'invalid_region', 'Invalid region code.');
    }
  }
  const qTokens = (opts.q ?? '')
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 6);
  const incBrgy = parseBool(opts.include_barangays, false);
  const limit = parseBoundedInt(opts.limit, 50, 1, 200, 'limit');
  const offset = parseBoundedInt(opts.offset, 0, 0, 10000, 'offset');

  const filteredLgus = yb.lgus
    .filter((r) => {
      if (typeFilter && String(r[1]) !== typeFilter) return false;
      if (regFilter && String(r[4]) !== regFilter) return false;
      if (qTokens.length > 0) {
        const hay = `${r[2]} ${r[3]} ${r[4]}`.toLowerCase();
        if (!qTokens.every((t) => hay.includes(t))) return false;
      }
      return true;
    })
    .slice(offset, offset + limit)
    .map((r) => ({
      slug: r[0],
      type: r[1],
      name: r[2],
      province: r[3] || null,
      region: r[4],
      income_class: r[5],
      population_ref: r[6],
      assets_php: r[7],
      liabilities_php: r[8],
      equity_php: r[9],
      revenue_php: r[10],
      expenses_php: r[11],
      surplus_php: r[12],
      cash_ending_php: r[13],
      submitted: r[14] === 1,
      audit_opinion: r[15],
      url: `${SITE_ORIGIN}/lgu/${r[0]}?fy=${year}`,
    }));

  const brgys = incBrgy
    ? yb.barangays
        .filter((b) => !regFilter || String(b[3]) === regFilter)
        .slice(offset, offset + limit)
        .map((b) => ({
          parent_slug: b[0],
          lgu_name: b[1],
          province: b[2] || null,
          region: b[3],
          total_barangays: b[4],
          barangays_with_fs: b[5],
          submission_rate_pct: b[6],
          assets_php: b[7],
          revenue_php: b[8],
          expenses_php: b[9],
          surplus_php: b[10],
        }))
    : undefined;

  return {
    meta: {
      fiscal_year: year,
      limit,
      offset,
      filters: { type: typeFilter, region: regFilter, q: opts.q ?? null },
    },
    data: {
      summary: yb.summary,
      lgus: filteredLgus,
      ...(brgys ? { barangays: brgys } : {}),
    },
  };
}

export async function getAuditOpinions(
  env: Env,
  origin: string,
  opts: {
    opinion?: string;
    type?: string;
    region?: string;
    q?: string;
    limit?: number | string;
    offset?: number | string;
  } = {}
) {
  const [ov, rows] = await Promise.all([loadOverviewData(env, origin), loadDirectory(env, origin)]);
  const opFilter = parseOptionalEnum(opts.opinion, VALID_OPINIONS, 'opinion');
  const typeFilter = parseOptionalEnum(opts.type, VALID_TYPES, 'type');
  let regFilter: string | null = null;
  if (opts.region) {
    regFilter = opts.region.trim().toUpperCase();
    if (!SAFE_REGION_RE.test(regFilter)) {
      throw new ApiError(400, 'invalid_region', 'Invalid region code.');
    }
  }
  const qLower = (opts.q ?? '').trim().toLowerCase();
  const limit = parseBoundedInt(opts.limit, 50, 1, 200, 'limit');
  const offset = parseBoundedInt(opts.offset, 0, 0, 10000, 'offset');

  const matching = rows.filter((d) => {
    if (!d.latestOpinion) return false;
    if (opFilter && d.latestOpinion !== opFilter) return false;
    if (typeFilter && d.type !== typeFilter) return false;
    if (regFilter && d.region !== regFilter) return false;
    if (qLower && !`${d.name} ${d.province}`.toLowerCase().includes(qLower)) return false;
    return true;
  });

  return {
    meta: {
      total_matching: matching.length,
      limit,
      offset,
      audited_years: ov.opinionsByYear.map((o) => o.year),
    },
    data: {
      opinions_by_year: ov.opinionsByYear,
      findings_summary: ov.findingsSummary ?? null,
      regional_unmodified_rate_2025: ov.regionsMeta.map((r) => ({
        region: r.code,
        name: r.shortName,
        unmodified_rate_pct: r.unmodifiedRate2025,
      })),
      lgus: matching.slice(offset, offset + limit).map(enrichDirectorySummary),
    },
  };
}

export async function getSourcesAndR2(env: Env, origin: string) {
  const ov = await loadOverviewData(env, origin);
  return {
    meta: {
      years_covered: ov.years,
      entity_count: ov.entityCount,
      r2_bucket: 'audits',
      r2_origin: R2_ORIGIN,
    },
    data: {
      accounting_eras: [
        { era: '2002–2007', standard: 'NGAS', source: 'Volume_III-B.pdf', unit: 'thousand_pesos', notes: 'Aggregate BS, I&E, and Cash Flow schedules with sub-accounts' },
        { era: '2008–2010 & 2012', standard: 'NGAS', source: 'Volume_III.pdf', unit: 'exact_pesos', notes: 'Municipalities tables + Section 6 Province/City Excerpts' },
        { era: '2011 & 2013–2014', standard: 'NGAS', source: '2011_Volume_III-A.pdf / 2013_Volume_III.pdf / 2014_Volume_I.pdf', unit: 'thousand_pesos', notes: 'Full 4-tier tables' },
        { era: '2015–2019', standard: 'PPSAS', source: 'Volume_I.pdf + Volume_II.pdf (2017+)', unit: 'thousand_pesos', notes: 'Transfers included in Revenue; itemized COA audit findings start CY 2017' },
        { era: '2020–2025', standard: 'IPSAS', source: 'Volume_I.pdf + Volume_II.pdf', unit: 'thousand_pesos', notes: 'Net Subsidies (2020+) & Net Non-Operating Income (2025+) split out' },
      ],
      psgc_enrichment: {
        reference: 'PSA PSGC Q2 2024 + 2015/2020/2024 Census Populations',
        active_provinces_matched: '82 / 82 (100.0%)',
        active_cities_matched: '149 / 149 (100.0%)',
        active_municipalities_matched: '1,491 / 1,493 (99.9%)',
      },
      r2_archives: {
        sqlite_database: `${R2_ORIGIN}/sqlite/lgu_financials.sqlite`,
        csv_exports: [
          `${R2_ORIGIN}/csv/lgus_enriched.csv`,
          `${R2_ORIGIN}/csv/lgu_financial_profiles.csv`,
          `${R2_ORIGIN}/csv/lgu_historical_line_items.csv`,
          `${R2_ORIGIN}/csv/barangay_financial_profiles.csv`,
          `${R2_ORIGIN}/csv/lgu_audit_opinions.csv`,
          `${R2_ORIGIN}/csv/lgu_audit_findings.csv`,
        ],
        manifests: [
          `${R2_ORIGIN}/manifests/verification_summary.json`,
          `${R2_ORIGIN}/manifests/psgc_match_report.json`,
          `${R2_ORIGIN}/manifests/audit_2002_2007.json`,
          `${R2_ORIGIN}/manifests/audit_excerpts_2008_2012.json`,
          `${R2_ORIGIN}/manifests/audit_opinions_report.json`,
          `${R2_ORIGIN}/manifests/parse_audit_report.json`,
        ],
      },
    },
  };
}

// ---------------------------------------------------------------------------
// Public HTTP Router (/api/v1/*)
// ---------------------------------------------------------------------------

function apiIndex(origin: string) {
  return {
    meta: {
      service: 'BetterGov.ph COA LGU Financial Statements Public API (v1)',
      years: `${MIN_YEAR}–${MAX_YEAR}`,
      documentation: `${origin}/docs`,
      openapi: `${origin}/api/v1/openapi.json`,
      mcp_endpoint: `${origin}/mcp`,
      r2_archive: R2_ORIGIN,
      disclaimer: COVERAGE_DISCLAIMER,
    },
    endpoints: [
      'GET /api/v1/overview',
      'GET /api/v1/lgus?q=&type=&region=&province=&income_class=&opinion=&sort=&order=&limit=&offset=',
      'GET /api/v1/lgus/{slug_or_psgc}?year=',
      'GET /api/v1/compare?slugs=city-makati,city-cebu-cebu&year=2025&metric=assets',
      'GET /api/v1/regions',
      'GET /api/v1/regions/{code}?type=&limit=&offset=',
      'GET /api/v1/years',
      'GET /api/v1/years/{year}?type=&region=&q=&include_barangays=&limit=&offset=',
      'GET /api/v1/opinions?opinion=&type=&region=&q=&limit=&offset=',
      'GET /api/v1/sources',
      'GET /api/v1/openapi.json',
    ],
  };
}

export async function handlePublicApi(request: Request, env: Env): Promise<Response> {
  if (request.method === 'OPTIONS') return preflight();
  if (request.method !== 'GET' && request.method !== 'HEAD') {
    return Response.json(
      { error: 'method_not_allowed', message: 'This API is read-only. Use GET.' },
      { status: 405, headers: { ...CORS_HEADERS, Allow: 'GET, HEAD, OPTIONS' } }
    );
  }

  const url = new URL(request.url);
  const origin = url.origin;
  const sp = url.searchParams;
  const sub = url.pathname.replace(/^\/api\/v1\/?/, '').replace(/\/+$/, '');
  const parts = sub ? sub.split('/') : [];

  try {
    if (parts.length === 0) {
      return ok(apiIndex(origin), 600);
    }

    const head = parts[0].toLowerCase();

    if (head === 'openapi.json' && parts.length === 1) {
      return ok(OPENAPI_SPEC, 3600);
    }

    if ((head === 'lgus' || head === 'directory') && parts.length <= 2) {
      if (parts.length === 1) {
        return ok(
          await searchLgus(env, origin, {
            q: sp.get('q') ?? undefined,
            type: sp.get('type') ?? undefined,
            region: sp.get('region') ?? undefined,
            province: sp.get('province') ?? undefined,
            income_class: sp.get('income_class') ?? undefined,
            opinion: sp.get('opinion') ?? undefined,
            sort: sp.get('sort') ?? undefined,
            order: sp.get('order') ?? undefined,
            limit: sp.get('limit') ?? undefined,
            offset: sp.get('offset') ?? undefined,
          })
        );
      }
      return ok(await getLgu(env, origin, parts[1], sp.get('year')));
    }

    if (head === 'compare' && parts.length === 1) {
      const slugs = sp.get('slugs') ?? '';
      return ok(await compareLgus(env, origin, slugs, sp.get('year'), sp.get('metric')));
    }

    if (head === 'overview' && parts.length === 1) {
      return ok(await getOverview(env, origin), 600);
    }

    if (head === 'regions') {
      if (parts.length === 1) {
        return ok(await getRegions(env, origin), 600);
      }
      if (parts.length === 2) {
        return ok(
          await getRegion(env, origin, parts[1], {
            type: sp.get('type') ?? undefined,
            limit: sp.get('limit') ?? undefined,
            offset: sp.get('offset') ?? undefined,
          }),
          600
        );
      }
    }

    if (head === 'years') {
      if (parts.length === 1) {
        return ok(await getYears(env, origin), 600);
      }
      if (parts.length === 2) {
        return ok(
          await getYearSummary(env, origin, parts[1], {
            type: sp.get('type') ?? undefined,
            region: sp.get('region') ?? undefined,
            q: sp.get('q') ?? undefined,
            include_barangays: sp.get('include_barangays') ?? undefined,
            limit: sp.get('limit') ?? undefined,
            offset: sp.get('offset') ?? undefined,
          }),
          600
        );
      }
    }

    if (head === 'opinions' && parts.length === 1) {
      return ok(
        await getAuditOpinions(env, origin, {
          opinion: sp.get('opinion') ?? undefined,
          type: sp.get('type') ?? undefined,
          region: sp.get('region') ?? undefined,
          q: sp.get('q') ?? undefined,
          limit: sp.get('limit') ?? undefined,
          offset: sp.get('offset') ?? undefined,
        }),
        600
      );
    }

    if (head === 'sources' && parts.length === 1) {
      return ok(await getSourcesAndR2(env, origin), 600);
    }

    throw new ApiError(404, 'not_found', `Unknown endpoint: /api/v1/${sub}. See /api/v1 for available endpoints.`);
  } catch (e) {
    return apiErrorResponse(e);
  }
}

export type LguType = 'province' | 'city' | 'municipality';
export type AuditOpinion = 'Unmodified' | 'Qualified' | 'Adverse' | 'Disclaimer' | 'Not Audited';

export interface TierYearTotals {
  lguCount: number;
  submittedCount: number;
  assets: number;
  liabilities: number;
  equity: number;
  revenue: number;
  expenses: number;
  subsidies?: number;
  nonOp?: number;
  surplus: number;
  cashEnd?: number;
}

export interface BarangayNationalTotals {
  parentCount: number;
  totalBrgys: number;
  withFs: number;
  assets: number;
  liabilities: number;
  equity: number;
  revenue: number;
  expenses: number;
  surplus: number;
}

export interface NationalYearSummary {
  year: number;
  std: string;
  all: TierYearTotals;
  province: TierYearTotals;
  city: TierYearTotals;
  municipality: TierYearTotals;
  barangay: BarangayNationalTotals;
}

export interface RegionMeta {
  code: string;
  name: string;
  shortName: string;
  islandGroup: string;
  latestLguCount: number;
  latestAssets: number;
  latestRevenue: number;
  latestEquity: number;
  unmodifiedRate2025: number;
}

export interface RegionYearSummary {
  year: number;
  lguCount: number;
  assets: number;
  liabilities: number;
  equity: number;
  revenue: number;
  expenses: number;
  surplus: number;
}

export interface OpinionYearSummary {
  year: number;
  total: number;
  Unmodified: number;
  Qualified: number;
  Adverse: number;
  Disclaimer: number;
  'Not Audited': number;
}

export interface PeerBenchmark {
  count: number;
  medianAssetsPc: number;
  medianRevPc: number;
  medianDebtRatio: number;
}

export interface HighlightLgu {
  slug: string;
  name: string;
  province: string;
  region: string;
  type: LguType;
  cityClass?: string | null;
  incomeClass?: string | null;
  pop?: number | null;
  assets: number;
  revenue?: number | null;
  equity?: number | null;
  opinion?: AuditOpinion | null;
  assetsPerCapita?: number;
  revenuePerCapita?: number;
}

export interface FindingsSummary {
  totalFindings: number;
  yearsCovered: number[];
  lguCountWithFindings: number;
  byCategory: Array<{ category: string; count: number }>;
  byYear: Array<{ year: number; count: number }>;
}

export interface OverviewData {
  years: number[];
  latestYear: number;
  entityCount: number;
  nationalByYear: NationalYearSummary[];
  regionsMeta: RegionMeta[];
  regionalByYear: Record<string, RegionYearSummary[]>;
  opinionsByYear: OpinionYearSummary[];
  findingsSummary?: FindingsSummary;
  peerBenchmarks: Record<string, PeerBenchmark>;
  highlights: {
    topProvinces: HighlightLgu[];
    topCities: HighlightLgu[];
    topMunicipalities: HighlightLgu[];
    topPerCapita: HighlightLgu[];
  };
}

export interface DirectoryEntry {
  lguId: number;
  slug: string;
  type: LguType;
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
  latestOpinion: AuditOpinion | null;
  yearsCount: number;
  assetsCagr: number | null;
  latestFindingsCount?: number;
}

export interface LguMeta {
  lguId: number;
  slug: string;
  type: LguType;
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
}

export interface LguYearFinancial {
  fy: number;
  lguType: string;
  repReg: string;
  std: 'NGAS' | 'PPSAS' | 'IPSAS' | string;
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

export interface HistoricalLineItems {
  cash: number | null;
  receivables: number | null;
  inventories: number | null;
  totalCurrentAssets: number | null;
  investments: number | null;
  ppe: number | null;
  otherAssets: number | null;
  currentLiab: number | null;
  ltLiab: number | null;
  totalLiabExclDef: number | null;
  deferredCredits: number | null;
  ira: number | null;
  propertyTax: number | null;
  otherLocalTaxes: number | null;
  serviceBusinessIncome: number | null;
  personalServices: number | null;
  mooe: number | null;
  finExpenses: number | null;
  subsidiesFrom: number | null;
  subsidiesTo: number | null;
  cashOp: number | null;
  cashInv: number | null;
  cashFin: number | null;
}

export interface BarangayYearAggregate {
  fy: number;
  totalBrgys: number | null;
  withFs: number | null;
  subRate: number | null;
  assets: number | null;
  liabilities: number | null;
  equity: number | null;
  revenue: number | null;
  expenses: number | null;
  surplus: number | null;
}

export interface AuditFindingItem {
  cat: string;
  text: string;
  amt: number | null;
  pg?: number;
}

export interface LguOpinionRecord {
  fy: number;
  opinion: AuditOpinion;
  rawOpinion: string;
  sourceFile: string;
  sourcePage: number;
  findings?: AuditFindingItem[];
}

export type RegionFindingsBundle = Record<string, Record<string, AuditFindingItem[]>>;

export interface LguDossier {
  meta: LguMeta;
  financials: LguYearFinancial[];
  historicalItems: Record<string, HistoricalLineItems>;
  barangays: BarangayYearAggregate[];
  opinions: LguOpinionRecord[];
}

export interface RegionBundle {
  region: RegionMeta;
  byYear: RegionYearSummary[];
  byTierYear: Record<string, RegionYearSummary[]>;
  lgus: Record<string, LguDossier>;
}

export interface YearLguRow {
  slug: string;
  type: LguType;
  name: string;
  province: string;
  region: string;
  incomeClass: string | null;
  pop: number | null;
  assets: number | null;
  liabilities: number | null;
  equity: number | null;
  revenue: number | null;
  expenses: number | null;
  surplus: number | null;
  cashEnd: number | null;
  submitted: number;
  opinion: AuditOpinion | null;
}

export interface YearBarangayRow {
  parentSlug: string | null;
  rawName: string;
  province: string;
  region: string;
  totalBrgys: number | null;
  withFs: number | null;
  subRate: number | null;
  assets: number | null;
  revenue: number | null;
  expenses: number | null;
  surplus: number | null;
}

export interface YearBundle {
  year: number;
  summary: NationalYearSummary;
  lgus: YearLguRow[];
  barangays: YearBarangayRow[];
}

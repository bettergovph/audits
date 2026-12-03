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

export interface NgaFsLine {
  section: string;
  lineItem: string;
  isTotal: boolean;
  amount: number | null;
  page: number;
}

export interface NgaDepartmentRow {
  id: number;
  name: string;
  code: string;
  category: string;
  agencyCount: number;
  assets: number | null;
  currentAssets: number | null;
  nonCurrentAssets: number | null;
  liabilities: number | null;
  currentLiabilities: number | null;
  nonCurrentLiabilities: number | null;
  netAssets: number | null;
  revenue: number | null;
  expenses: number | null;
  surplusCurrentOps: number | null;
  netSubsidy: number | null;
  surplusDeficit: number | null;
  cashOperating: number | null;
  cashInvesting: number | null;
  cashFinancing: number | null;
  cashEnding: number | null;
  appropriations: number | null;
  allotments: number | null;
  obligations: number | null;
  disbursements: number | null;
  unobligated: number | null;
  unpaid: number | null;
  obligationRatePct: number | null;
  disbursementRatePct: number | null;
  ppe: number | null;
  disallowances: number | null;
  advances: number | null;
  opinions: Record<'Unmodified' | 'Qualified' | 'Adverse' | 'Disclaimer', number>;
  statements: {
    sfp: NgaFsLine[];
    sfperf: NgaFsLine[];
    scf: NgaFsLine[];
  };
}

export interface NgaAgencyRow {
  id: number;
  deptId: number;
  deptName: string;
  deptCode: string;
  name: string;
  acronym: string | null;
  agencyType: string;
  address: string | null;
  appropriations: number | null;
  allotments: number | null;
  obligations: number | null;
  disbursements: number | null;
  unobligated: number | null;
  unpaid: number | null;
  obligationRatePct: number | null;
  disbursementRatePct: number | null;
  cash: number | null;
  receivables: number | null;
  disallowances: number | null;
  advances: number | null;
  ppe: number | null;
  finLiabilities: number | null;
  trustLiabilities: number | null;
  revenue: number | null;
  expenses: number | null;
  opinion: AuditOpinion | null;
  opinionScope: string | null;
  modifiedReasonsCount: number;
  modifiedReasons: string | null;
  priorRecsTotal: number | null;
  priorRecsImpl: number | null;
  priorRecsNotImpl: number | null;
  priorRecsReiterated: number | null;
  priorRecsRestated: number | null;
  priorRecsNotReiterated: number | null;
  priorRecsImplRatePct: number | null;
  findingsCount: number;
  findingsAmount: number;
}

export interface NgaOpinionRow {
  id: number;
  scope: 'ncr_cluster' | 'regional_suc' | 'regional_saa';
  clusterOrRegion: string;
  agencyName: string;
  acronym: string | null;
  agencyId: number | null;
  deptCode: string | null;
  opinion: 'Unmodified' | 'Qualified' | 'Adverse' | 'Disclaimer';
  reasonsCount: number;
  reasonsText: string | null;
  sourcePage: number;
}

export interface NgaFindingRow {
  id: number;
  scope: 'ncr_nga' | 'common_financial' | 'regional_suc' | 'regional_saa';
  categoryNo: string | null;
  categoryTitle: string;
  agencyName: string | null;
  agencyId: number | null;
  deptCode: string | null;
  projectOrFund: string | null;
  observation: string;
  recommendation: string | null;
  agencyCount: number | null;
  amount: number | null;
  secondaryAmount: number | null;
  sourcePage: number;
}

export interface NgaFindingCategory {
  scope: string;
  categoryNo: string | null;
  categoryTitle: string;
  count: number;
  totalAmount: number;
}

export interface NgaPriorYearRecRow {
  id: number;
  scope: 'ncr_cluster' | 'regional_suc' | 'regional_saa';
  clusterOrRegion: string;
  agencyName: string;
  agencyId: number | null;
  deptCode: string | null;
  total: number;
  implemented: number;
  notImplemented: number;
  reiterated: number | null;
  restated: number | null;
  notReiterated: number | null;
  implRatePct: number | null;
  remarks: string | null;
  sourcePage: number;
}

export interface NgaDisallowanceRow {
  agencyId: number;
  agencyName: string;
  deptName: string;
  deptCode: string;
  amount: number;
  advances: number | null;
  opinion: AuditOpinion | null;
}

export interface NgaOverdraftRow {
  id: number;
  deptName: string;
  agencyName: string;
  agencyId: number | null;
  actCode: string | null;
  ps: number | null;
  mooe: number | null;
  finex: number | null;
  co: number | null;
  total: number | null;
  sourcePage: number;
}

export interface NgaCommitmentFeeRow {
  id: number;
  section: string | null;
  creditor: string | null;
  availingAgency: string;
  agencyId: number | null;
  project: string | null;
  loanAccount: string | null;
  amount: number | null;
  sourcePage: number;
}

export interface NgaYearBundle {
  meta: {
    year: number;
    availableYears: number[];
    accountingStandard: string;
    sources: Array<{
      volume: string;
      filename: string;
      pages: number;
      sha256: string;
      standard: string;
    }>;
    reconciliation: {
      deptFsAssetsDiffPct: number | null;
      saaodbAllotmentsDiffPct: number | null;
      schedulesMaxDiffPct: number | null;
      ncrPriorRecsMatched: string | null;
      appropriationsSpfNote: string | null;
    };
  };
  kpis: {
    departmentCount: number;
    agencyCount: number;
    assets: number;
    liabilities: number;
    netAssets: number;
    revenue: number;
    expenses: number;
    surplusDeficit: number;
    cashEnding: number;
    appropriations: number;
    allotments: number;
    obligations: number;
    disbursements: number;
    unobligated: number;
    unpaid: number;
    obligationRatePct: number;
    disbursementRatePct: number;
    cashTotal: number;
    receivablesTotal: number;
    disallowancesTotal: number;
    disallowancesCount: number;
    advancesTotal: number;
    ppeTotal: number;
    finLiabilitiesTotal: number;
    trustLiabilitiesTotal: number;
    overdraftTotal: number;
    commitmentFeesTotal: number;
    opinionsTotal: number;
    opinionsCounts: Record<'Unmodified' | 'Qualified' | 'Adverse' | 'Disclaimer', number>;
    opinionsByScope: Record<string, Record<string, number>>;
    findingsTotal: number;
    findingsNcrAmount: number;
    findingsCommonFinAmount: number;
    priorRecsNcrTotal: number;
    priorRecsNcrImpl: number;
    priorRecsNcrImplRatePct: number;
    priorRecsTotalRows: number;
  };
  departments: NgaDepartmentRow[];
  agencies: NgaAgencyRow[];
  opinions: NgaOpinionRow[];
  findings: NgaFindingRow[];
  findingsCategories: NgaFindingCategory[];
  priorYearRecs: NgaPriorYearRecRow[];
  compliance: {
    disallowances: NgaDisallowanceRow[];
    overdrafts: NgaOverdraftRow[];
    commitmentFees: NgaCommitmentFeeRow[];
  };
}

export interface NgaOverviewYearRow {
  year: number;
  accountingStandard: string;
  departmentCount: number;
  agencyCount: number;
  assets: number;
  liabilities: number;
  netAssets: number;
  revenue: number;
  expenses: number;
  surplusDeficit: number;
  allotments: number;
  obligations: number;
  disbursements: number;
  opinionsTotal: number;
  opinionsUnmodified: number;
  opinionsQualified: number;
  opinionsAdverse: number;
  opinionsDisclaimer: number;
  findingsTotal: number;
  priorRecsTotal: number;
  deptFsAssetsDiffPct: number | null;
  saaodbAllotmentsDiffPct: number | null;
}

export interface NgaOverviewData {
  generatedAt: string;
  availableYears: number[];
  years: NgaOverviewYearRow[];
}

export interface NgaDepartmentIndexEntry {
  id: number;
  slug: string;
  code: string;
  name: string;
  category: string;
  isActive: boolean;
  firstYear: number;
  latestYear: number;
  yearsCount: number;
  agencyCount: number;
  latestAssets: number | null;
  latestLiabilities: number | null;
  latestNetAssets: number | null;
  latestRevenue: number | null;
  latestExpenses: number | null;
  latestSurplusDeficit: number | null;
  latestAllotments: number | null;
  latestObligations: number | null;
  latestDisbursements: number | null;
  latestObligationRatePct: number | null;
  latestDisbursementRatePct: number | null;
  latestDisallowances: number | null;
  latestPpe: number | null;
  latestOpinions: {
    Unmodified: number;
    Qualified: number;
    Adverse: number;
    Disclaimer: number;
  };
  latestFindingsCount: number;
  assetsCagr: number | null;
}

export interface NgaDepartmentIndexData {
  generatedAt: string;
  count: number;
  activeCount: number;
  departments: NgaDepartmentIndexEntry[];
}

export interface NgaDepartmentYearHistory {
  year: number;
  accountingStandard: string;
  agencyCount: number;
  assets: number | null;
  currentAssets: number | null;
  nonCurrentAssets: number | null;
  liabilities: number | null;
  currentLiabilities: number | null;
  nonCurrentLiabilities: number | null;
  netAssets: number | null;
  revenue: number | null;
  expenses: number | null;
  surplusCurrentOps: number | null;
  netSubsidy: number | null;
  surplusDeficit: number | null;
  cashOperating: number | null;
  cashInvesting: number | null;
  cashFinancing: number | null;
  cashEnding: number | null;
  appropriations: number | null;
  allotments: number | null;
  obligations: number | null;
  disbursements: number | null;
  unobligated: number | null;
  unpaid: number | null;
  obligationRatePct: number | null;
  disbursementRatePct: number | null;
  ppe: number | null;
  disallowances: number | null;
  advances: number | null;
  opinions: {
    Unmodified: number;
    Qualified: number;
    Adverse: number;
    Disclaimer: number;
  };
  findingsCount: number;
  findingsAmount: number;
  priorRecsCount: number;
}

export interface NgaDepartmentDossier {
  meta: {
    id: number;
    slug: string;
    code: string;
    name: string;
    category: string;
    isActive: boolean;
    firstYear: number;
    latestYear: number;
    yearsCount: number;
    availableYears: number[];
    assetsCagr: number | null;
  };
  history: NgaDepartmentYearHistory[];
  statementsByYear: Record<
    string,
    {
      sfp: NgaFsLine[];
      sfperf: NgaFsLine[];
      scf: NgaFsLine[];
    }
  >;
  agenciesByYear: Record<string, NgaAgencyRow[]>;
  opinionsByYear: Record<string, NgaOpinionRow[]>;
  findingsByYear: Record<string, NgaFindingRow[]>;
  priorRecsByYear: Record<string, NgaPriorYearRecRow[]>;
  complianceByYear: Record<
    string,
    {
      overdrafts: NgaOverdraftRow[];
      commitmentFees: NgaCommitmentFeeRow[];
    }
  >;
}

export interface SourceDocumentSpotCheck {
  kind: 'record' | 'structure' | 'scanned_errata';
  verified: boolean;
  checkedPage: number;
  table: string | null;
  anchorLabel: string | null;
  matchedKeyword: string | null;
  matchedAmount: string | null;
}

export interface SourceDocumentEntry {
  id: string;
  scope: 'NGA' | 'LGU';
  year: number;
  volume: string;
  filename: string;
  r2Key: string;
  zipMember: string;
  title: string;
  accountingStandard: string;
  coaUrl: string;
  pages: number;
  sizeBytes: number;
  sizeLabel: string;
  sha256: string;
  extractionMethod: string;
  spotCheck: SourceDocumentSpotCheck;
}

export interface AuditCheckRow {
  scope: 'NGA' | 'LGU';
  year: number;
  category: string;
  check: string;
  leftLabel: string;
  leftValue: number | string;
  rightLabel: string;
  rightValue: number | string;
  valueKind: 'php' | 'count' | 'pct' | 'text';
  diffText: string;
  status: 'EXACT' | 'EXPLAINED' | 'WARN';
  note: string;
}

export interface CsvExportAuditRow {
  scope: 'NGA' | 'LGU';
  filename: string;
  relPath: string;
  table: string;
  csvRows: number;
  dbRows: number;
  cidErrors: number;
  sizeBytes: number;
  sizeLabel: string;
}

export interface DownloadAssetEntry {
  name: string;
  description: string;
  localUrl?: string;
  r2Key?: string;
  sizeLabel: string;
  countLabel: string;
}

export interface SourcesMethodologyData {
  generatedAt: string;
  gitCommit: string;
  defaultR2BaseUrl: string;
  coaPortalUrl: string;
  summary: {
    totalPdfs: number;
    ngaPdfs: number;
    lguPdfs: number;
    ngaYearsSpan: string;
    lguYearsSpan: string;
    totalPdfPages: number;
    totalPdfBytes: number;
    totalPdfSizeLabel: string;
    totalCsvFiles: number;
    totalCsvRows: number;
    totalCidErrors: number;
    totalChecks: number;
    checksExact: number;
    checksExplained: number;
    checksWarn: number;
    spotChecksPassed: number;
    recordSpotChecksPassed: number;
    recordSpotChecksTotal: number;
    webBundleCount: number;
  };
  documents: SourceDocumentEntry[];
  checks: AuditCheckRow[];
  csvExports: CsvExportAuditRow[];
  downloads: {
    ngaWebJson: DownloadAssetEntry[];
    lguWebJson: DownloadAssetEntry[];
    warehouses: DownloadAssetEntry[];
  };
}

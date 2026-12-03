import { useCallback, useEffect, useRef, useState } from 'react';
import type {
  AuditOpinion,
  DirectoryEntry,
  LguDossier,
  LguType,
  NgaDepartmentDossier,
  NgaDepartmentIndexData,
  NgaOverviewData,
  NgaYearBundle,
  OverviewData,
  RegionBundle,
  RegionFindingsBundle,
  SourcesMethodologyData,
  YearBarangayRow,
  YearBundle,
  YearLguRow,
} from '../types';

interface RawDirectoryPayload {
  columns: string[];
  rows: unknown[][];
}

interface RawYearPayload {
  year: number;
  summary: YearBundle['summary'];
  lgus: unknown[][];
  barangays: unknown[][];
}

function hydrateDirectory(raw: RawDirectoryPayload): DirectoryEntry[] {
  return raw.rows.map((r) => ({
    lguId: Number(r[0]),
    slug: String(r[1]),
    type: String(r[2]) as LguType,
    name: String(r[3] ?? ''),
    province: String(r[4] ?? ''),
    region: String(r[5] ?? ''),
    psgc: r[6] ? String(r[6]) : null,
    incomeClass: r[7] ? String(r[7]) : null,
    cityClass: r[8] ? String(r[8]) : null,
    islandGroup: r[9] ? String(r[9]) : null,
    pop: r[10] === null || r[10] === undefined ? null : Number(r[10]),
    latestYear: Number(r[11] ?? 2025),
    latestAssets: r[12] === null || r[12] === undefined ? null : Number(r[12]),
    latestLiabilities: r[13] === null || r[13] === undefined ? null : Number(r[13]),
    latestEquity: r[14] === null || r[14] === undefined ? null : Number(r[14]),
    latestRevenue: r[15] === null || r[15] === undefined ? null : Number(r[15]),
    latestExpenses: r[16] === null || r[16] === undefined ? null : Number(r[16]),
    latestSurplus: r[17] === null || r[17] === undefined ? null : Number(r[17]),
    latestOpinion: r[18] ? (String(r[18]) as AuditOpinion) : null,
    yearsCount: Number(r[19] ?? 1),
    assetsCagr: r[20] === null || r[20] === undefined ? null : Number(r[20]),
    latestFindingsCount: r[21] === null || r[21] === undefined ? 0 : Number(r[21]),
  }));
}

function hydrateYear(raw: RawYearPayload): YearBundle {
  const lgus: YearLguRow[] = raw.lgus.map((r) => ({
    slug: String(r[0]),
    type: String(r[1]) as LguType,
    name: String(r[2] ?? ''),
    province: String(r[3] ?? ''),
    region: String(r[4] ?? ''),
    incomeClass: r[5] ? String(r[5]) : null,
    pop: r[6] === null || r[6] === undefined ? null : Number(r[6]),
    assets: r[7] === null || r[7] === undefined ? null : Number(r[7]),
    liabilities: r[8] === null || r[8] === undefined ? null : Number(r[8]),
    equity: r[9] === null || r[9] === undefined ? null : Number(r[9]),
    revenue: r[10] === null || r[10] === undefined ? null : Number(r[10]),
    expenses: r[11] === null || r[11] === undefined ? null : Number(r[11]),
    surplus: r[12] === null || r[12] === undefined ? null : Number(r[12]),
    cashEnd: r[13] === null || r[13] === undefined ? null : Number(r[13]),
    submitted: Number(r[14] ?? 1),
    opinion: r[15] ? (String(r[15]) as AuditOpinion) : null,
  }));

  const barangays: YearBarangayRow[] = raw.barangays.map((r) => ({
    parentSlug: r[0] ? String(r[0]) : null,
    rawName: String(r[1] ?? ''),
    province: String(r[2] ?? ''),
    region: String(r[3] ?? ''),
    totalBrgys: r[4] === null || r[4] === undefined ? null : Number(r[4]),
    withFs: r[5] === null || r[5] === undefined ? null : Number(r[5]),
    subRate: r[6] === null || r[6] === undefined ? null : Number(r[6]),
    assets: r[7] === null || r[7] === undefined ? null : Number(r[7]),
    revenue: r[8] === null || r[8] === undefined ? null : Number(r[8]),
    expenses: r[9] === null || r[9] === undefined ? null : Number(r[9]),
    surplus: r[10] === null || r[10] === undefined ? null : Number(r[10]),
  }));

  return { year: raw.year, summary: raw.summary, lgus, barangays };
}

export function useLguData() {
  const [overview, setOverview] = useState<OverviewData | null>(null);
  const [directory, setDirectory] = useState<DirectoryEntry[]>([]);
  const [loadingBase, setLoadingBase] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const regionCache = useRef<Map<string, RegionBundle>>(new Map());
  const findingsCache = useRef<Map<string, RegionFindingsBundle>>(new Map());
  const yearCache = useRef<Map<number, YearBundle>>(new Map());
  const ngaOverviewCache = useRef<NgaOverviewData | null>(null);
  const ngaDepartmentsCache = useRef<NgaDepartmentIndexData | null>(null);
  const ngaDeptDossierCache = useRef<Map<string, NgaDepartmentDossier>>(new Map());
  const ngaYearCache = useRef<Map<number, NgaYearBundle>>(new Map());
  const sourcesMethodologyCache = useRef<SourcesMethodologyData | null>(null);
  const slugIndexRef = useRef<Map<string, DirectoryEntry>>(new Map());

  useEffect(() => {
    let cancelled = false;
    async function loadBase() {
      try {
        const [ovRes, dirRes] = await Promise.all([
          fetch('/data/overview.json'),
          fetch('/data/directory.json'),
        ]);
        if (!ovRes.ok || !dirRes.ok) {
          throw new Error('Failed to load LGU financial data bundles');
        }
        const ov: OverviewData = await ovRes.json();
        const dirRaw: RawDirectoryPayload = await dirRes.json();
        const dir = hydrateDirectory(dirRaw);
        if (cancelled) return;
        const idx = new Map<string, DirectoryEntry>();
        for (const item of dir) idx.set(item.slug, item);
        slugIndexRef.current = idx;
        setOverview(ov);
        setDirectory(dir);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Unable to load dataset');
        }
      } finally {
        if (!cancelled) setLoadingBase(false);
      }
    }
    loadBase();
    return () => {
      cancelled = true;
    };
  }, []);

  const loadRegion = useCallback(async (code: string): Promise<RegionBundle | null> => {
    const clean = code.toUpperCase();
    const cached = regionCache.current.get(clean);
    if (cached) return cached;
    const res = await fetch(`/data/regions/${encodeURIComponent(clean)}.json`);
    if (!res.ok) return null;
    const bundle: RegionBundle = await res.json();
    regionCache.current.set(clean, bundle);
    return bundle;
  }, []);

  const loadRegionFindings = useCallback(async (code: string): Promise<RegionFindingsBundle> => {
    const clean = code.toUpperCase();
    const cached = findingsCache.current.get(clean);
    if (cached) return cached;
    try {
      const res = await fetch(`/data/findings/${encodeURIComponent(clean)}.json`);
      if (!res.ok) return {};
      const bundle: RegionFindingsBundle = await res.json();
      findingsCache.current.set(clean, bundle);
      return bundle;
    } catch {
      return {};
    }
  }, []);

  const loadLguDossier = useCallback(
    async (slug: string): Promise<LguDossier | null> => {
      const mergeFindings = (dossier: LguDossier, rf: RegionFindingsBundle): LguDossier => {
        const slugFindings = rf[slug] ?? {};
        return {
          ...dossier,
          opinions: dossier.opinions.map((op) => ({
            ...op,
            findings: slugFindings[String(op.fy)] ?? [],
          })),
        };
      };

      const entry = slugIndexRef.current.get(slug);
      if (entry) {
        const [rb, rf] = await Promise.all([
          loadRegion(entry.region),
          loadRegionFindings(entry.region),
        ]);
        if (rb && rb.lgus[slug]) return mergeFindings(rb.lgus[slug], rf);
      }
      // Fallback search across regions if needed
      if (overview) {
        for (const r of overview.regionsMeta) {
          const rb = await loadRegion(r.code);
          if (rb && rb.lgus[slug]) {
            const rf = await loadRegionFindings(r.code);
            return mergeFindings(rb.lgus[slug], rf);
          }
        }
      }
      return null;
    },
    [loadRegion, loadRegionFindings, overview]
  );

  const loadYear = useCallback(async (year: number): Promise<YearBundle | null> => {
    const cached = yearCache.current.get(year);
    if (cached) return cached;
    const res = await fetch(`/data/years/${year}.json`);
    if (!res.ok) return null;
    const raw: RawYearPayload = await res.json();
    const bundle = hydrateYear(raw);
    yearCache.current.set(year, bundle);
    return bundle;
  }, []);

  const loadNgaOverview = useCallback(async (): Promise<NgaOverviewData | null> => {
    if (ngaOverviewCache.current) return ngaOverviewCache.current;
    const res = await fetch('/data/nga/overview.json');
    if (!res.ok) return null;
    const data: NgaOverviewData = await res.json();
    ngaOverviewCache.current = data;
    return data;
  }, []);

  const loadNgaDepartments = useCallback(async (): Promise<NgaDepartmentIndexData | null> => {
    if (ngaDepartmentsCache.current) return ngaDepartmentsCache.current;
    const res = await fetch('/data/nga/departments.json');
    if (!res.ok) return null;
    const data: NgaDepartmentIndexData = await res.json();
    ngaDepartmentsCache.current = data;
    return data;
  }, []);

  const loadNgaDepartmentDossier = useCallback(async (slug: string): Promise<NgaDepartmentDossier | null> => {
    const clean = slug.toLowerCase();
    const cached = ngaDeptDossierCache.current.get(clean);
    if (cached) return cached;
    const res = await fetch(`/data/nga/departments/${encodeURIComponent(clean)}.json`);
    if (!res.ok) return null;
    const data: NgaDepartmentDossier = await res.json();
    ngaDeptDossierCache.current.set(clean, data);
    return data;
  }, []);

  const loadNgaYear = useCallback(async (year: number): Promise<NgaYearBundle | null> => {
    const cached = ngaYearCache.current.get(year);
    if (cached) return cached;
    const res = await fetch(`/data/nga/years/${year}.json`);
    if (!res.ok) return null;
    const bundle: NgaYearBundle = await res.json();
    ngaYearCache.current.set(year, bundle);
    return bundle;
  }, []);

  const loadSourcesMethodology = useCallback(async (): Promise<SourcesMethodologyData | null> => {
    if (sourcesMethodologyCache.current) return sourcesMethodologyCache.current;
    const res = await fetch('/data/sources_methodology.json');
    if (!res.ok) return null;
    const data: SourcesMethodologyData = await res.json();
    sourcesMethodologyCache.current = data;
    return data;
  }, []);

  return {
    overview,
    directory,
    loadingBase,
    error,
    loadRegion,
    loadLguDossier,
    loadYear,
    loadNgaOverview,
    loadNgaDepartments,
    loadNgaDepartmentDossier,
    loadNgaYear,
    loadSourcesMethodology,
  };
}

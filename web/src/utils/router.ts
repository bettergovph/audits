export type AppRoute =
  | { view: 'home' }
  | { view: 'overview' }
  | { view: 'directory' }
  | { view: 'lgu'; slug: string; year?: number }
  | { view: 'regions' }
  | { view: 'region'; code: string }
  | { view: 'year'; year: number }
  | { view: 'opinions' }
  | { view: 'sources' }
  | { view: 'methodology' }
  | { view: 'about' }
  | { view: 'nga-overview' }
  | { view: 'nga-departments' }
  | { view: 'nga-department'; slug: string; year?: number }
  | { view: 'nga-year'; year: number };

const SAFE_SLUG_RE = /^[a-z0-9][a-z0-9-]{0,100}$/;
const SAFE_REGION_RE = /^(?:NCR|CAR|NIR|BARMM|R0[1-9]|R1[0-3]|R04A|R04B)$/;

export function parseRoute(pathname: string, search = ''): AppRoute {
  const clean = pathname.replace(/\/+$/, '') || '/';
  const params = new URLSearchParams(search);
  const yrParam = params.get('fy');
  const parsedYr = yrParam && /^(199[7-9]|200\d|201\d|202[0-5])$/.test(yrParam) ? Number(yrParam) : undefined;

  if (clean === '/') return { view: 'home' };
  if (clean === '/local' || clean === '/lgu') return { view: 'overview' };
  if (clean === '/lgus' || clean === '/directory') return { view: 'directory' };
  if (clean === '/regions') return { view: 'regions' };
  if (clean === '/opinions') return { view: 'opinions' };
  if (clean === '/sources') return { view: 'sources' };
  if (clean === '/methodology') return { view: 'methodology' };
  if (clean === '/about') return { view: 'about' };

  const lguMatch = clean.match(/^\/lgu\/([^/]+)$/);
  if (lguMatch && SAFE_SLUG_RE.test(lguMatch[1])) {
    return { view: 'lgu', slug: lguMatch[1], year: parsedYr };
  }

  const regMatch = clean.match(/^\/regions\/([^/]+)$/);
  if (regMatch) {
    const code = regMatch[1].toUpperCase();
    if (SAFE_REGION_RE.test(code)) {
      return { view: 'region', code };
    }
  }

  const yrMatch = clean.match(/^\/year\/(\d{4})$/);
  if (yrMatch) {
    const y = Number(yrMatch[1]);
    if (y >= 2002 && y <= 2025) {
      return { view: 'year', year: y };
    }
  }

  if (clean === '/nga') {
    return { view: 'nga-overview' };
  }
  if (clean === '/nga/departments') {
    return { view: 'nga-departments' };
  }
  const ngaDeptMatch = clean.match(/^\/nga\/departments?\/([^/]+)$/);
  if (ngaDeptMatch) {
    const slug = ngaDeptMatch[1].toLowerCase();
    if (SAFE_SLUG_RE.test(slug)) {
      return { view: 'nga-department', slug, year: parsedYr };
    }
  }
  if (clean === '/nga/year') {
    return { view: 'nga-year', year: 2025 };
  }
  const ngaYrMatch = clean.match(/^\/nga\/year\/(\d{4})$/);
  if (ngaYrMatch) {
    const y = Number(ngaYrMatch[1]);
    if (y >= 1997 && y <= 2025) {
      return { view: 'nga-year', year: y };
    }
    return { view: 'nga-year', year: 2025 };
  }

  return { view: 'home' };
}

export function routeToPath(route: AppRoute): string {
  switch (route.view) {
    case 'home':
      return '/';
    case 'overview':
      return '/local';
    case 'directory':
      return '/lgus';
    case 'lgu':
      return route.year ? `/lgu/${route.slug}?fy=${route.year}` : `/lgu/${route.slug}`;
    case 'regions':
      return '/regions';
    case 'region':
      return `/regions/${route.code}`;
    case 'year':
      return `/year/${route.year}`;
    case 'opinions':
      return '/opinions';
    case 'sources':
      return '/sources';
    case 'methodology':
      return '/methodology';
    case 'about':
      return '/about';
    case 'nga-overview':
      return '/nga';
    case 'nga-departments':
      return '/nga/departments';
    case 'nga-department':
      return route.year ? `/nga/departments/${route.slug}?fy=${route.year}` : `/nga/departments/${route.slug}`;
    case 'nga-year':
      return `/nga/year/${route.year}`;
  }
}

export function updateDocumentMeta(route: AppRoute, lguTitle?: string, deptTitle?: string): void {
  if (typeof document === 'undefined') return;
  let title = 'audits.bettergov.ph · Philippine Public Audits Explorer (National & Local)';
  switch (route.view) {
    case 'home':
      title = 'audits.bettergov.ph · Philippine Public Audits (National & Local)';
      break;
    case 'overview':
      title = 'Local Government Financial Reports (CY 2002–2025) · audits.bettergov.ph';
      break;
    case 'lgu':
      title = lguTitle
        ? `${lguTitle} Financial Statements (2002–2025) · audits.bettergov.ph`
        : 'Locality Financial Statements · audits.bettergov.ph';
      break;
    case 'directory':
      title = 'LGU Financial Directory · audits.bettergov.ph';
      break;
    case 'regions':
      title = '18 Philippine Regions (2002–2025) · audits.bettergov.ph';
      break;
    case 'region':
      title = `${route.code} Regional LGU Financials · audits.bettergov.ph`;
      break;
    case 'year':
      title = `CY ${route.year} LGU Financial Statements · audits.bettergov.ph`;
      break;
    case 'opinions':
      title = 'COA LGU Audit Opinions (2008–2025) · audits.bettergov.ph';
      break;
    case 'sources':
      title = 'Data Sources & Downloads · audits.bettergov.ph';
      break;
    case 'methodology':
      title = 'Methodology & Quality Checks · audits.bettergov.ph';
      break;
    case 'about':
      title = 'About · audits.bettergov.ph';
      break;
    case 'nga-overview':
      title = 'National Government Agencies Overview (1997–2025) · audits.bettergov.ph';
      break;
    case 'nga-departments':
      title = 'National Government Departments Directory (2001–2025) · audits.bettergov.ph';
      break;
    case 'nga-department':
      title = `${deptTitle ?? route.slug.toUpperCase()} · National Government Audits · audits.bettergov.ph`;
      break;
    case 'nga-year':
      title = `CY ${route.year} National Government Agencies (NGA) Audit Report · audits.bettergov.ph`;
      break;
  }
  document.title = title;
}

export type AppRoute =
  | { view: 'overview' }
  | { view: 'directory' }
  | { view: 'lgu'; slug: string; year?: number }
  | { view: 'regions' }
  | { view: 'region'; code: string }
  | { view: 'year'; year: number }
  | { view: 'opinions' }
  | { view: 'methodology' };

const SAFE_SLUG_RE = /^[a-z0-9][a-z0-9-]{0,100}$/;
const SAFE_REGION_RE = /^(?:NCR|CAR|NIR|BARMM|R0[1-9]|R1[0-3]|R04A|R04B)$/;

export function parseRoute(pathname: string, search = ''): AppRoute {
  const clean = pathname.replace(/\/+$/, '') || '/';
  const params = new URLSearchParams(search);
  const yrParam = params.get('fy');
  const parsedYr = yrParam && /^(200[2-9]|201\d|202[0-5])$/.test(yrParam) ? Number(yrParam) : undefined;

  if (clean === '/') return { view: 'overview' };
  if (clean === '/lgus' || clean === '/directory') return { view: 'directory' };
  if (clean === '/regions') return { view: 'regions' };
  if (clean === '/opinions') return { view: 'opinions' };
  if (clean === '/methodology') return { view: 'methodology' };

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

  return { view: 'overview' };
}

export function routeToPath(route: AppRoute): string {
  switch (route.view) {
    case 'overview':
      return '/';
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
    case 'methodology':
      return '/methodology';
  }
}

export function updateDocumentMeta(route: AppRoute, lguTitle?: string): void {
  if (typeof document === 'undefined') return;
  let title = 'BetterGov.ph · COA LGU Financial Statements Explorer (2002–2025)';
  switch (route.view) {
    case 'lgu':
      title = lguTitle
        ? `${lguTitle} Financial Statements (2002–2025) · BetterGov.ph`
        : 'Locality Financial Statements · BetterGov.ph';
      break;
    case 'directory':
      title = 'LGU Financial Directory · BetterGov.ph';
      break;
    case 'regions':
      title = '18 Philippine Regions (2002–2025) · BetterGov.ph';
      break;
    case 'region':
      title = `${route.code} Regional LGU Financials · BetterGov.ph`;
      break;
    case 'year':
      title = `CY ${route.year} LGU Financial Statements · BetterGov.ph`;
      break;
    case 'opinions':
      title = 'COA Audit Opinions (2008–2025) · BetterGov.ph';
      break;
    case 'methodology':
      title = 'Methodology & Accounting Standards · BetterGov.ph';
      break;
  }
  document.title = title;
}

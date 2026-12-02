import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BarChart3,
  BookOpen,
  Building2,
  Calendar,
  Code2,
  MapPin,
  Menu,
  Search,
  ShieldCheck,
  X,
} from 'lucide-react';
import { useLguData } from './hooks/useLguData';
import { fmtInt } from './utils/format';
import {
  parseRoute,
  routeToPath,
  updateDocumentMeta,
  type AppRoute,
} from './utils/router';
import { LocalitySearch } from './components/LocalitySearch';
import { OverviewTab } from './components/OverviewTab';
import { LocalityPage } from './components/LocalityPage';
import { DirectoryTab } from './components/DirectoryTab';
import { RegionsTab } from './components/RegionsTab';
import { YearView } from './components/YearView';
import { OpinionsTab } from './components/OpinionsTab';
import { MethodologyTab } from './components/MethodologyTab';

// TODO(security): Public read-only civic transparency explorer over published COA LGU
// financial reports (CY 2002-2025); no authentication, session tokens, PII, or write endpoints.

const NAV_TABS = [
  { id: 'overview', label: 'Overview', icon: BarChart3 },
  { id: 'directory', label: 'LGU Directory', icon: Building2 },
  { id: 'regions', label: '18 Regions', icon: MapPin },
  { id: 'year', label: 'By Year', icon: Calendar },
  { id: 'opinions', label: 'Audit Opinions', icon: ShieldCheck },
  { id: 'methodology', label: 'Methodology', icon: BookOpen },
] as const;

const POPULAR_LOCALITIES: { label: string; name: string; type: 'city' | 'province' }[] = [
  { label: 'Makati City', name: 'Makati', type: 'city' },
  { label: 'Quezon City', name: 'Quezon City', type: 'city' },
  { label: 'Cebu City', name: 'Cebu', type: 'city' },
  { label: 'Davao City', name: 'Davao', type: 'city' },
  { label: 'Baguio City', name: 'Baguio', type: 'city' },
  { label: 'Iloilo City', name: 'Iloilo', type: 'city' },
  { label: 'Province of Cebu', name: 'Cebu', type: 'province' },
  { label: 'Province of Bulacan', name: 'Bulacan', type: 'province' },
];

export default function App() {
  const [route, setRoute] = useState<AppRoute>(() =>
    typeof window !== 'undefined'
      ? parseRoute(window.location.pathname, window.location.search)
      : { view: 'overview' }
  );
  const [activeYear, setActiveYear] = useState<number>(() => {
    const init =
      typeof window !== 'undefined'
        ? parseRoute(window.location.pathname, window.location.search)
        : { view: 'overview' as const };
    return init.view === 'year' ? init.year : 2025;
  });
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [mobileSearchOpen, setMobileSearchOpen] = useState(false);

  const { overview, directory, loadingBase, error, loadRegion, loadLguDossier, loadYear } = useLguData();

  const navigate = useCallback((next: AppRoute, replace = false) => {
    setMobileMenuOpen(false);
    setMobileSearchOpen(false);
    setRoute(next);
    if (next.view === 'year') {
      setActiveYear(next.year);
    }
    const targetPath = routeToPath(next);
    if (typeof window !== 'undefined' && `${window.location.pathname}${window.location.search}` !== targetPath) {
      if (replace) {
        window.history.replaceState(null, '', targetPath);
      } else {
        window.history.pushState(null, '', targetPath);
      }
    }
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  useEffect(() => {
    const onPop = () => {
      const parsed = parseRoute(window.location.pathname, window.location.search);
      setRoute(parsed);
      if (parsed.view === 'year') {
        setActiveYear(parsed.year);
      }
    };
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setMobileMenuOpen(false);
        setMobileSearchOpen(false);
      }
    };
    const mq = window.matchMedia('(min-width: 901px)');
    const onMqChange = (e: MediaQueryListEvent) => {
      if (e.matches) {
        setMobileMenuOpen(false);
        setMobileSearchOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    mq.addEventListener('change', onMqChange);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      mq.removeEventListener('change', onMqChange);
    };
  }, []);

  const activeLguEntry = useMemo(() => {
    if (route.view !== 'lgu') return undefined;
    return directory.find((d) => d.slug === route.slug);
  }, [route, directory]);

  useEffect(() => {
    updateDocumentMeta(route, activeLguEntry?.name);
  }, [route, activeLguEntry]);

  const quickJumpPills = useMemo(() => {
    if (!directory.length) return [];
    return POPULAR_LOCALITIES.map((p) => {
      const hit = directory.find((d) => d.type === p.type && d.name.toLowerCase() === p.name.toLowerCase());
      return hit ? { label: p.label, slug: hit.slug } : null;
    }).filter((x): x is { label: string; slug: string } => x !== null);
  }, [directory]);

  const openLgu = useCallback(
    (slug: string, fy?: number) => {
      navigate({ view: 'lgu', slug, year: fy });
    },
    [navigate]
  );

  const openRegion = useCallback(
    (code: string) => {
      navigate({ view: 'region', code });
    },
    [navigate]
  );

  const openYear = useCallback(
    (yr: number) => {
      setActiveYear(yr);
      navigate({ view: 'year', year: yr });
    },
    [navigate]
  );

  const activeTabId = useMemo(() => {
    if (route.view === 'region') return 'regions';
    if (route.view === 'lgu') return 'directory';
    return route.view;
  }, [route.view]);

  const handleSelectTab = useCallback(
    (tabId: (typeof NAV_TABS)[number]['id']) => {
      switch (tabId) {
        case 'overview':
          navigate({ view: 'overview' });
          break;
        case 'directory':
          navigate({ view: 'directory' });
          break;
        case 'regions':
          navigate({ view: 'regions' });
          break;
        case 'year':
          navigate({ view: 'year', year: activeYear });
          break;
        case 'opinions':
          navigate({ view: 'opinions' });
          break;
        case 'methodology':
          navigate({ view: 'methodology' });
          break;
      }
    },
    [navigate, activeYear]
  );

  return (
    <div>
      {/* Official Announcement Strip */}
      <div className="ed-beta-bar">
        <div className="ed-beta-inner">
          <div className="ed-beta-left">
            <span className="ed-beta-flag">BetterGov.ph · Public Finance</span>
            <span className="ed-beta-long">
              Commission on Audit (COA) Annual Financial Reports — Local Government Units (CY 2002–2025)
            </span>
            <span className="ed-beta-short">COA LGU Reports (2002–2025)</span>
          </div>
          <span className="mono ed-beta-count" style={{ fontSize: 11, opacity: 0.9 }}>
            {overview ? `${fmtInt(overview.entityCount)} Localities · 24 Fiscal Years` : 'Loading archive...'}
          </span>
        </div>
      </div>

      {/* Sticky Header */}
      <header className="app-header">
        <div className="header-inner">
          <div className="header-top">
            <button
              type="button"
              className="brand-block"
              onClick={() => navigate({ view: 'overview' })}
            >
              <img
                src="/logos/bettergov-primary.png"
                alt="BetterGov.ph"
                className="brand-logo"
              />
              <span className="brand-divider" />
              <span className="brand-tagline">
                COA LGU Financial Statements
                <br />
                24-Year Civic Explorer (2002–2025)
              </span>
            </button>

            <div className="header-controls">
              <LocalitySearch
                directory={directory}
                onSelect={(slug) => openLgu(slug)}
                compact
                placeholder="Jump to any City, Municipality, or Province..."
              />
            </div>

            <div className="mobile-header-actions">
              <button
                type="button"
                className={`mobile-icon-btn ${mobileSearchOpen ? 'is-open' : ''}`}
                aria-label={mobileSearchOpen ? 'Close locality search' : 'Search localities'}
                aria-expanded={mobileSearchOpen}
                onClick={() => {
                  setMobileSearchOpen((v) => !v);
                  setMobileMenuOpen(false);
                }}
              >
                {mobileSearchOpen ? <X size={18} /> : <Search size={18} />}
              </button>
              <button
                type="button"
                className={`mobile-icon-btn ${mobileMenuOpen ? 'is-open' : ''}`}
                aria-label={mobileMenuOpen ? 'Close navigation menu' : 'Open navigation menu'}
                aria-expanded={mobileMenuOpen}
                aria-controls="mobile-nav-drawer"
                onClick={() => {
                  setMobileMenuOpen((v) => !v);
                  setMobileSearchOpen(false);
                }}
              >
                {mobileMenuOpen ? <X size={20} /> : <Menu size={20} />}
              </button>
            </div>
          </div>

          {mobileSearchOpen && (
            <div className="mobile-search-bar">
              <LocalitySearch
                directory={directory}
                onSelect={(slug) => openLgu(slug)}
                compact
                placeholder="Search City, Municipality, Province, or PSGC..."
              />
            </div>
          )}

          <nav className="nav-tabs" aria-label="Primary navigation">
            {NAV_TABS.map((tab) => {
              const Icon = tab.icon;
              const isActive = activeTabId === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  className={`nav-tab ${isActive ? 'active' : ''}`}
                  onClick={() => handleSelectTab(tab.id)}
                >
                  <Icon size={15} />
                  {tab.label}
                </button>
              );
            })}
            <a className="nav-tab" href="/docs" style={{ textDecoration: 'none' }}>
              <Code2 size={15} />
              API &amp; MCP
            </a>
          </nav>
        </div>

        {mobileMenuOpen && (
          <>
            <div
              className="mobile-nav-backdrop"
              aria-hidden="true"
              onClick={() => setMobileMenuOpen(false)}
            />
            <nav id="mobile-nav-drawer" className="mobile-nav-drawer" aria-label="Mobile navigation">
              <div className="mobile-nav-search">
                <LocalitySearch
                  directory={directory}
                  onSelect={(slug) => openLgu(slug)}
                  compact
                  placeholder="Jump to any City, Municipality, or Province..."
                />
              </div>
              <div className="mobile-nav-list">
                {NAV_TABS.map((tab) => {
                  const Icon = tab.icon;
                  const isActive = activeTabId === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      className={`mobile-nav-item ${isActive ? 'active' : ''}`}
                      onClick={() => handleSelectTab(tab.id)}
                    >
                      <Icon size={17} />
                      <span>{tab.label}</span>
                    </button>
                  );
                })}
                <div className="mobile-nav-divider" />
                <a className="mobile-nav-item" href="/docs">
                  <Code2 size={17} />
                  <span>API &amp; MCP Docs</span>
                </a>
                <a className="mobile-nav-item" href="/api/v1/openapi.json">
                  <Code2 size={17} />
                  <span>OpenAPI 3.1 Spec</span>
                </a>
              </div>
              <div className="mobile-nav-meta">
                {overview ? `${fmtInt(overview.entityCount)} Localities · 24 Fiscal Years (2002–2025)` : 'Loading archive...'}
              </div>
            </nav>
          </>
        )}
      </header>

      {/* Hero Masthead on Overview */}
      {route.view === 'overview' && (
        <section className="ed-masthead">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>Republic of the Philippines · Commission on Audit Archive</span>
              <span>CY 2002–2025 · 47 Audit Volumes Normalized</span>
            </div>
            <h1 className="ed-masthead-title">
              Understand Your Locality&rsquo;s Finances Across Two Decades
            </h1>
            <p className="ed-masthead-lede">
              Explore reconstructed Balance Sheets, Statements of Financial Performance, Cash Flows,
              Barangay aggregates, and Audit Opinions for every Philippine Province, City, and Municipality.
            </p>

            <div className="locality-hero-search">
              <LocalitySearch
                directory={directory}
                onSelect={(slug) => openLgu(slug)}
              />
              {quickJumpPills.length > 0 && (
                <div className="quick-pills">
                  <span className="mono" style={{ fontSize: 10.5, letterSpacing: '0.1em', textTransform: 'uppercase', opacity: 0.85 }}>
                    Popular:
                  </span>
                  {quickJumpPills.map((p) => (
                    <button
                      key={p.slug}
                      type="button"
                      className="quick-pill"
                      onClick={() => openLgu(p.slug)}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </section>
      )}

      {/* Main Content */}
      <main className="app-main">
        {error && (
          <div className="ed-scope-banner" style={{ borderLeftColor: 'var(--ed-red)' }}>
            <strong>Error loading data:</strong> {error}
          </div>
        )}

        {loadingBase || !overview ? (
          <div className="card">
            <div className="card-body">Loading 24-year COA LGU dataset...</div>
          </div>
        ) : (
          <>
            {route.view === 'overview' && (
              <OverviewTab
                overview={overview}
                onOpenLgu={(slug) => openLgu(slug)}
                onOpenRegion={openRegion}
                onOpenYear={openYear}
                onJumpTab={(v) => navigate({ view: v })}
              />
            )}

            {route.view === 'lgu' && (
              <LocalityPage
                slug={route.slug}
                initialYear={route.year}
                overview={overview}
                directory={directory}
                loadLguDossier={loadLguDossier}
                onBack={() => navigate({ view: 'overview' })}
                onOpenRegion={openRegion}
              />
            )}

            {route.view === 'directory' && (
              <DirectoryTab
                directory={directory}
                overview={overview}
                onOpenLgu={(slug) => openLgu(slug)}
              />
            )}

            {(route.view === 'regions' || route.view === 'region') && (
              <RegionsTab
                overview={overview}
                activeRegionCode={route.view === 'region' ? route.code : undefined}
                loadRegion={loadRegion}
                onSelectRegion={openRegion}
                onBackToRegions={() => navigate({ view: 'regions' })}
                onOpenLgu={(slug) => openLgu(slug)}
              />
            )}

            {route.view === 'year' && (
              <YearView
                year={route.year}
                overview={overview}
                loadYear={loadYear}
                onSelectYear={openYear}
                onOpenLgu={(slug, fy) => openLgu(slug, fy)}
              />
            )}

            {route.view === 'opinions' && (
              <OpinionsTab
                overview={overview}
                directory={directory}
                onOpenLgu={(slug) => openLgu(slug)}
              />
            )}

            {route.view === 'methodology' && <MethodologyTab />}
          </>
        )}
      </main>

      {/* Darkest Navy Footer */}
      <footer className="ed-footer">
        <div className="ed-footer-inner">
          <div className="ed-footer-top">
            <div>
              <img src="/logos/bettergov-inverse.png" alt="BetterGov.ph" className="ed-footer-logo" />
              <p className="ed-footer-desc">
                Open civic public-finance explorer reconstructing 24 years of Commission on Audit (COA) Annual Financial Reports on Local Governments (CY 2002–2025), enriched with PSA PSGC Q2 2024 classifications and census populations.
              </p>
            </div>
            <div>
              <div className="eyebrow" style={{ color: 'rgba(255,255,255,0.65)', marginBottom: 10 }}>
                Explore
              </div>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'overview' })}>National Overview</button>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'directory' })}>LGU Directory</button>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'regions' })}>18 Philippine Regions</button>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'opinions' })}>Audit Opinions</button>
            </div>
            <div>
              <div className="eyebrow" style={{ color: 'rgba(255,255,255,0.65)', marginBottom: 10 }}>
                Data Sources
              </div>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'methodology' })}>COA LGU AFR (2002–2025)</button>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'methodology' })}>PSA PSGC Q2 2024 &amp; Census</button>
              <button type="button" className="ed-footer-link" onClick={() => openYear(2025)}>Latest Report: CY 2025</button>
              <a className="ed-footer-link" href="/docs">REST API &amp; MCP Server (/docs)</a>
              <a className="ed-footer-link" href="/api/v1/openapi.json">OpenAPI 3.1 Spec</a>
            </div>
          </div>
          <div style={{ paddingTop: 18, display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10, fontSize: 12, color: 'rgba(255,255,255,0.65)' }}>
            <span>BetterGov.ph Civic Tech · MIT License</span>
            <span>All monetary figures normalized to exact Philippine Pesos (₱)</span>
          </div>
        </div>
      </footer>
    </div>
  );
}

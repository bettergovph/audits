import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  BarChart3,
  BookOpen,
  Building2,
  Calendar,
  ChevronDown,
  Code2,
  FileText,
  Info,
  Landmark,
  MapPin,
  Menu,
  Search,
  ShieldCheck,
  X,
} from 'lucide-react';
import { useLguData } from './hooks/useLguData';
import { fmtInt, fmtTierLabel } from './utils/format';
import {
  parseRoute,
  routeToPath,
  updateDocumentMeta,
  type AppRoute,
} from './utils/router';
import { LocalitySearch } from './components/LocalitySearch';
import { DepartmentSearch } from './components/DepartmentSearch';
import { UnifiedSearch } from './components/UnifiedSearch';
import { HomePage } from './components/HomePage';
import type { NgaDepartmentIndexEntry, SourcesMethodologyData } from './types';
import { OverviewTab } from './components/OverviewTab';
import { LocalityPage } from './components/LocalityPage';
import { DirectoryTab } from './components/DirectoryTab';
import { RegionsTab } from './components/RegionsTab';
import { YearView } from './components/YearView';
import { OpinionsTab } from './components/OpinionsTab';
import { SourcesTab } from './components/SourcesTab';
import { MethodologyTab } from './components/MethodologyTab';
import { AboutTab } from './components/AboutTab';
import { NgaOverviewPage } from './components/NgaOverviewPage';
import { NgaDepartmentsPage } from './components/NgaDepartmentsPage';
import { NgaDepartmentPage } from './components/NgaDepartmentPage';
import { NgaYearPage } from './components/NgaYearPage';

// TODO(security): Public read-only civic transparency explorer over published COA LGU
// financial reports (CY 2002-2025); no authentication, session tokens, PII, or write endpoints.

const LGU_SUBNAV_TABS = [
  { id: 'overview', label: 'Overview', icon: BarChart3 },
  { id: 'directory', label: 'LGU Directory', icon: Building2 },
  { id: 'regions', label: '18 Regions', icon: MapPin },
  { id: 'year', label: 'By Year', icon: Calendar },
  { id: 'opinions', label: 'Audit Opinions', icon: ShieldCheck },
] as const;

const NGA_SUBNAV_TABS = [
  { id: 'nga-overview', label: 'Overview', icon: BarChart3 },
  { id: 'nga-departments', label: 'By Department', icon: Building2 },
  { id: 'nga-year', label: 'By Year', icon: Calendar },
] as const;

const POPULAR_DEPARTMENTS = ['deped', 'dpwh', 'doh', 'dof', 'dnd', 'dilg', 'dotr', 'dswd'];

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
      : { view: 'home' }
  );
  const [activeYear, setActiveYear] = useState<number>(() => {
    const init =
      typeof window !== 'undefined'
        ? parseRoute(window.location.pathname, window.location.search)
        : { view: 'home' as const };
    return init.view === 'year' ? init.year : 2025;
  });
  const [activeNgaYear, setActiveNgaYear] = useState<number>(() => {
    const init =
      typeof window !== 'undefined'
        ? parseRoute(window.location.pathname, window.location.search)
        : { view: 'home' as const };
    return init.view === 'nga-year' ? init.year : 2025;
  });
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [mobileSearchOpen, setMobileSearchOpen] = useState(false);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [ngaDepartments, setNgaDepartments] = useState<NgaDepartmentIndexEntry[]>([]);
  const [sourcesData, setSourcesData] = useState<SourcesMethodologyData | null>(null);
  const [loadingSources, setLoadingSources] = useState(true);
  const aboutMenuRef = useRef<HTMLDivElement | null>(null);
  const aboutHoverTimer = useRef<number | null>(null);

  const {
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
  } = useLguData();

  const navigate = useCallback((next: AppRoute, replace = false) => {
    setMobileMenuOpen(false);
    setMobileSearchOpen(false);
    setAboutOpen(false);
    setRoute(next);
    if (next.view === 'year') {
      setActiveYear(next.year);
    } else if (next.view === 'nga-year') {
      setActiveNgaYear(next.year);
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
      } else if (parsed.view === 'nga-year') {
        setActiveNgaYear(parsed.year);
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
        setAboutOpen(false);
      }
    };
    const onMouseDown = (e: MouseEvent) => {
      if (aboutMenuRef.current && !aboutMenuRef.current.contains(e.target as Node)) {
        setAboutOpen(false);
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
    document.addEventListener('mousedown', onMouseDown);
    mq.addEventListener('change', onMqChange);
    return () => {
      window.removeEventListener('keydown', onKeyDown);
      document.removeEventListener('mousedown', onMouseDown);
      mq.removeEventListener('change', onMqChange);
      if (aboutHoverTimer.current) {
        window.clearTimeout(aboutHoverTimer.current);
      }
    };
  }, []);

  const handleAboutEnter = () => {
    if (aboutHoverTimer.current) {
      window.clearTimeout(aboutHoverTimer.current);
      aboutHoverTimer.current = null;
    }
    setAboutOpen(true);
  };

  const handleAboutLeave = () => {
    if (aboutHoverTimer.current) window.clearTimeout(aboutHoverTimer.current);
    aboutHoverTimer.current = window.setTimeout(() => setAboutOpen(false), 140);
  };

  useEffect(() => {
    let cancelled = false;
    loadNgaDepartments()
      .then((res) => {
        if (!cancelled && res) {
          setNgaDepartments(res.departments);
        }
      })
      .catch(() => {
        // Silent fallback; overview/departments views handle explicit load states
      });
    return () => {
      cancelled = true;
    };
  }, [loadNgaDepartments]);

  useEffect(() => {
    let cancelled = false;
    setLoadingSources(true);
    loadSourcesMethodology()
      .then((res) => {
        if (!cancelled) {
          setSourcesData(res);
          setLoadingSources(false);
        }
      })
      .catch(() => {
        if (!cancelled) setLoadingSources(false);
      });
    return () => {
      cancelled = true;
    };
  }, [loadSourcesMethodology]);

  const activeLguEntry = useMemo(() => {
    if (route.view !== 'lgu') return undefined;
    return directory.find((d) => d.slug === route.slug);
  }, [route, directory]);

  const activeNgaDeptEntry = useMemo(() => {
    if (route.view !== 'nga-department') return undefined;
    return ngaDepartments.find((d) => d.slug === route.slug);
  }, [route, ngaDepartments]);

  const stickyEntityTitle = useMemo(() => {
    if (route.view === 'nga-department') {
      return activeNgaDeptEntry?.name ?? route.slug.toUpperCase();
    }
    if (route.view === 'lgu' && activeLguEntry) {
      return activeLguEntry.type === 'province'
        ? `Province of ${activeLguEntry.name}`
        : activeLguEntry.name;
    }
    return null;
  }, [route, activeNgaDeptEntry, activeLguEntry]);

  const headerRef = useRef<HTMLElement | null>(null);
  const stickyEntityBarRef = useRef<HTMLDivElement | null>(null);
  const [showStickyEntityTitle, setShowStickyEntityTitle] = useState(false);

  useEffect(() => {
    if (!stickyEntityTitle) {
      setShowStickyEntityTitle(false);
      return;
    }

    const updateSticky = () => {
      const heroTitle = document.querySelector('[data-entity-hero] h1');
      const headerEl = headerRef.current;
      if (!heroTitle || !headerEl) {
        setShowStickyEntityTitle(false);
        return;
      }
      const stickyHeight = stickyEntityBarRef.current?.offsetHeight ?? 0;
      const baseHeaderBottom = headerEl.getBoundingClientRect().bottom - stickyHeight;
      setShowStickyEntityTitle(heroTitle.getBoundingClientRect().bottom <= baseHeaderBottom);
    };

    updateSticky();
    const rafId = window.requestAnimationFrame(updateSticky);
    window.addEventListener('scroll', updateSticky, { passive: true });
    window.addEventListener('resize', updateSticky);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('scroll', updateSticky);
      window.removeEventListener('resize', updateSticky);
    };
  }, [stickyEntityTitle, route]);

  useEffect(() => {
    updateDocumentMeta(
      route,
      activeLguEntry?.name,
      route.view === 'nga-department'
        ? activeNgaDeptEntry
          ? `${activeNgaDeptEntry.code} — ${activeNgaDeptEntry.name}`
          : route.slug.toUpperCase()
        : undefined
    );
  }, [route, activeLguEntry, activeNgaDeptEntry]);

  const quickJumpPills = useMemo(() => {
    if (!directory.length) return [];
    return POPULAR_LOCALITIES.map((p) => {
      const hit = directory.find((d) => d.type === p.type && d.name.toLowerCase() === p.name.toLowerCase());
      return hit ? { label: p.label, slug: hit.slug } : null;
    }).filter((x): x is { label: string; slug: string } => x !== null);
  }, [directory]);

  const popularDeptPills = useMemo(() => {
    if (!ngaDepartments.length) return [];
    return POPULAR_DEPARTMENTS.map((slug) => {
      const hit = ngaDepartments.find((d) => d.slug === slug);
      return hit ? { label: hit.code, slug: hit.slug } : null;
    }).filter((x): x is { label: string; slug: string } => x !== null);
  }, [ngaDepartments]);

  const ngaDeptCounts = useMemo(() => {
    const activeCount = ngaDepartments.filter((d) => d.isActive).length;
    return {
      activeCount,
      historicalCount: ngaDepartments.length - activeCount,
    };
  }, [ngaDepartments]);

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

  const isNgaScope =
    route.view === 'nga-overview' ||
    route.view === 'nga-departments' ||
    route.view === 'nga-department' ||
    route.view === 'nga-year';
  const isLguScope =
    !isNgaScope &&
    route.view !== 'home' &&
    route.view !== 'sources' &&
    route.view !== 'methodology' &&
    route.view !== 'about';

  const activeLguSubTabId = useMemo(() => {
    if (route.view === 'region') return 'regions';
    if (route.view === 'lgu') return 'directory';
    return route.view;
  }, [route.view]);

  const activeNgaSubTabId = useMemo(() => {
    if (route.view === 'nga-department') return 'nga-departments';
    return route.view;
  }, [route.view]);

  const handleSelectLguSubTab = useCallback(
    (tabId: (typeof LGU_SUBNAV_TABS)[number]['id']) => {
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
      }
    },
    [navigate, activeYear]
  );

  const handleSelectNgaSubTab = useCallback(
    (tabId: (typeof NGA_SUBNAV_TABS)[number]['id']) => {
      if (tabId === 'nga-overview') {
        navigate({ view: 'nga-overview' });
      } else if (tabId === 'nga-departments') {
        navigate({ view: 'nga-departments' });
      } else {
        navigate({ view: 'nga-year', year: activeNgaYear });
      }
    },
    [navigate, activeNgaYear]
  );

  return (
    <div>
      {/* Official Announcement Strip */}
      <div className="ed-beta-bar">
        <div className="ed-beta-inner">
          <div className="ed-beta-left">
            <span className="ed-beta-flag">audits.bettergov.ph</span>
            <span>
              {isNgaScope
                ? 'Commission on Audit (COA) Annual Financial Reports — National Government Agencies (CY 1997–2025)'
                : route.view === 'home' || route.view === 'sources' || route.view === 'methodology' || route.view === 'about'
                ? 'Commission on Audit (COA) Open Public Finance Archive — National (CY 1997–2025) & Local (CY 2002–2025)'
                : 'Commission on Audit (COA) Annual Financial Reports — Local Government Units (CY 2002–2025)'}
            </span>
          </div>
          <span className="mono" style={{ fontSize: 11, opacity: 0.9 }}>
            {isNgaScope
              ? '29 Fiscal Years · CY 1997–2025 Archive'
              : route.view === 'home' || route.view === 'sources' || route.view === 'methodology' || route.view === 'about'
              ? `${sourcesData?.summary.totalPdfs ?? 100} Official PDFs · ${sourcesData?.summary.totalChecks ?? 181} Quality Checks`
              : overview
              ? `${fmtInt(overview.entityCount)} Localities · 24 Fiscal Years`
              : 'Loading archive...'}
          </span>
        </div>
      </div>

      {/* Sticky Header */}
      <header className="app-header" ref={headerRef}>
        <div className="header-inner">
          <div className="header-top">
            <button
              type="button"
              className="brand-block"
              onClick={() => navigate({ view: 'home' })}
            >
              <img
                src="/logos/bettergov-primary.png"
                alt="BetterGov.ph"
                className="brand-logo"
              />
              <span className="brand-divider" />
              <span className="brand-tagline">
                audits.bettergov.ph
                <br />
                Philippine Public Audits (National &amp; Local)
              </span>
            </button>

            <div className="header-controls">
              {isNgaScope ? (
                <DepartmentSearch
                  departments={ngaDepartments}
                  onSelect={(slug) => navigate({ view: 'nga-department', slug })}
                  compact
                  placeholder="Jump to any National Department..."
                />
              ) : isLguScope ? (
                <LocalitySearch
                  directory={directory}
                  onSelect={(slug) => openLgu(slug)}
                  compact
                  placeholder="Jump to any City, Municipality, or Province..."
                />
              ) : (
                <UnifiedSearch
                  departments={ngaDepartments}
                  directory={directory}
                  onSelectDepartment={(slug) => navigate({ view: 'nga-department', slug })}
                  onSelectLgu={(slug) => openLgu(slug)}
                  compact
                  placeholder="Jump to any National Department or LGU..."
                />
              )}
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
              {isNgaScope ? (
                <DepartmentSearch
                  departments={ngaDepartments}
                  onSelect={(slug) => navigate({ view: 'nga-department', slug })}
                  compact
                  placeholder="Jump to any National Department..."
                />
              ) : isLguScope ? (
                <LocalitySearch
                  directory={directory}
                  onSelect={(slug) => openLgu(slug)}
                  compact
                  placeholder="Search City, Municipality, Province, or PSGC..."
                />
              ) : (
                <UnifiedSearch
                  departments={ngaDepartments}
                  directory={directory}
                  onSelectDepartment={(slug) => navigate({ view: 'nga-department', slug })}
                  onSelectLgu={(slug) => openLgu(slug)}
                  compact
                  placeholder="Search any National Department or LGU..."
                />
              )}
            </div>
          )}

          {/* Primary Main Nav: National | LGU | About (submenu: Sources, Methodology, API & MCP, About) */}
          <nav className="nav-tabs" aria-label="Main navigation">
            <button
              type="button"
              className={`nav-tab ${isNgaScope ? 'active' : ''}`}
              onClick={() => navigate({ view: 'nga-overview' })}
            >
              <Landmark size={15} />
              National
            </button>
            <button
              type="button"
              className={`nav-tab ${isLguScope ? 'active' : ''}`}
              onClick={() => navigate({ view: 'overview' })}
            >
              <Building2 size={15} />
              LGU
            </button>

            <div
              className="nav-dropdown"
              ref={aboutMenuRef}
              onMouseEnter={handleAboutEnter}
              onMouseLeave={handleAboutLeave}
            >
              <button
                type="button"
                className={`nav-tab ${
                  route.view === 'sources' || route.view === 'methodology' || route.view === 'about' || aboutOpen
                    ? 'active'
                    : ''
                }`}
                aria-haspopup="menu"
                aria-expanded={aboutOpen}
                onClick={() => setAboutOpen((v) => !v)}
              >
                <Info size={15} />
                About
                <ChevronDown
                  size={13}
                  style={{
                    opacity: 0.75,
                    transition: 'transform 0.15s',
                    transform: aboutOpen ? 'rotate(180deg)' : 'none',
                  }}
                />
              </button>

              {aboutOpen && (
                <div className="nav-dropdown-menu" role="menu">
                  <button
                    type="button"
                    role="menuitem"
                    className={`nav-dropdown-item ${route.view === 'sources' ? 'active' : ''}`}
                    onClick={() => navigate({ view: 'sources' })}
                  >
                    <FileText size={15} className="nav-dropdown-icon" />
                    <div>
                      <div className="nav-dropdown-title">Data Sources</div>
                      <div className="nav-dropdown-desc">
                        {sourcesData?.summary.totalPdfs ?? 100} COA PDFs, SHA-256 checksums &amp; downloads
                      </div>
                    </div>
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    className={`nav-dropdown-item ${route.view === 'methodology' ? 'active' : ''}`}
                    onClick={() => navigate({ view: 'methodology' })}
                  >
                    <BookOpen size={15} className="nav-dropdown-icon" />
                    <div>
                      <div className="nav-dropdown-title">Methodology</div>
                      <div className="nav-dropdown-desc">
                        Extraction pipeline, schema &amp; {sourcesData?.summary.totalChecks ?? 181} quality checks
                      </div>
                    </div>
                  </button>
                  <a
                    href="/docs"
                    role="menuitem"
                    className="nav-dropdown-item"
                    onClick={() => setAboutOpen(false)}
                  >
                    <Code2 size={15} className="nav-dropdown-icon" />
                    <div>
                      <div className="nav-dropdown-title">API &amp; MCP</div>
                      <div className="nav-dropdown-desc">
                        Public REST API (/api/v1) &amp; MCP server (/mcp)
                      </div>
                    </div>
                  </a>
                  <button
                    type="button"
                    role="menuitem"
                    className={`nav-dropdown-item ${route.view === 'about' ? 'active' : ''}`}
                    onClick={() => navigate({ view: 'about' })}
                  >
                    <Info size={15} className="nav-dropdown-icon" />
                    <div>
                      <div className="nav-dropdown-title">About</div>
                      <div className="nav-dropdown-desc">
                        About audits.bettergov.ph &amp; BetterGov.ph
                      </div>
                    </div>
                  </button>
                </div>
              )}
            </div>
          </nav>
        </div>

        {/* Mobile Scope Switcher (<= 900px) so Home / National / LGU stay visible */}
        <div className="mobile-scope-bar" role="navigation" aria-label="Primary scope">
          <button
            type="button"
            className={`mobile-scope-btn ${route.view === 'home' ? 'active' : ''}`}
            onClick={() => navigate({ view: 'home' })}
          >
            Home
          </button>
          <button
            type="button"
            className={`mobile-scope-btn ${isNgaScope ? 'active' : ''}`}
            onClick={() => navigate({ view: 'nga-overview' })}
          >
            <Landmark size={13} />
            National
          </button>
          <button
            type="button"
            className={`mobile-scope-btn ${isLguScope ? 'active' : ''}`}
            onClick={() => navigate({ view: 'overview' })}
          >
            <Building2 size={13} />
            LGU
          </button>
        </div>

        {/* Contextual Subnav */}
        {(isNgaScope || isLguScope) && (
          <div className="subnav-bar">
            <div className="subnav-inner">
              <div className="subnav-tabs" role="navigation" aria-label={isNgaScope ? 'National sections' : 'LGU sections'}>
                {isNgaScope
                  ? NGA_SUBNAV_TABS.map((tab) => {
                      const Icon = tab.icon;
                      const isActive = activeNgaSubTabId === tab.id;
                      return (
                        <button
                          key={tab.id}
                          type="button"
                          className={`subnav-tab ${isActive ? 'active' : ''}`}
                          onClick={() => handleSelectNgaSubTab(tab.id)}
                        >
                          <Icon size={13} />
                          {tab.label}
                        </button>
                      );
                    })
                  : LGU_SUBNAV_TABS.map((tab) => {
                      const Icon = tab.icon;
                      const isActive = activeLguSubTabId === tab.id;
                      return (
                        <button
                          key={tab.id}
                          type="button"
                          className={`subnav-tab ${isActive ? 'active' : ''}`}
                          onClick={() => handleSelectLguSubTab(tab.id)}
                        >
                          <Icon size={13} />
                          {tab.label}
                        </button>
                      );
                    })}
              </div>
            </div>
          </div>
        )}

        {stickyEntityTitle && showStickyEntityTitle && (
          <div className="sticky-entity-bar" ref={stickyEntityBarRef}>
            <div className="sticky-entity-inner">
              <span className="sticky-entity-title">{stickyEntityTitle}</span>
            </div>
          </div>
        )}

        {mobileMenuOpen && (
          <>
            <div
              className="mobile-nav-backdrop"
              aria-hidden="true"
              onClick={() => setMobileMenuOpen(false)}
            />
            <nav id="mobile-nav-drawer" className="mobile-nav-drawer" aria-label="Mobile navigation">
              <div className="mobile-nav-search">
                {isNgaScope ? (
                  <DepartmentSearch
                    departments={ngaDepartments}
                    onSelect={(slug) => navigate({ view: 'nga-department', slug })}
                    compact
                    placeholder="Jump to any National Department..."
                  />
                ) : isLguScope ? (
                  <LocalitySearch
                    directory={directory}
                    onSelect={(slug) => openLgu(slug)}
                    compact
                    placeholder="Jump to any City, Municipality, or Province..."
                  />
                ) : (
                  <UnifiedSearch
                    departments={ngaDepartments}
                    directory={directory}
                    onSelectDepartment={(slug) => navigate({ view: 'nga-department', slug })}
                    onSelectLgu={(slug) => openLgu(slug)}
                    compact
                    placeholder="Search any National Department or LGU..."
                  />
                )}
              </div>
              <div className="mobile-nav-list">
                <div className="mobile-nav-group-label">National (NGA 1997–2025)</div>
                {NGA_SUBNAV_TABS.map((tab) => {
                  const Icon = tab.icon;
                  const isActive = activeNgaSubTabId === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      className={`mobile-nav-item ${isActive ? 'active' : ''}`}
                      onClick={() => handleSelectNgaSubTab(tab.id)}
                    >
                      <Icon size={17} />
                      <span>{tab.label}</span>
                    </button>
                  );
                })}
                <div className="mobile-nav-divider" />
                <div className="mobile-nav-group-label">Local Government Units (LGU 2002–2025)</div>
                {LGU_SUBNAV_TABS.map((tab) => {
                  const Icon = tab.icon;
                  const isActive = isLguScope && activeLguSubTabId === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      className={`mobile-nav-item ${isActive ? 'active' : ''}`}
                      onClick={() => handleSelectLguSubTab(tab.id)}
                    >
                      <Icon size={17} />
                      <span>{tab.label}</span>
                    </button>
                  );
                })}
                <div className="mobile-nav-divider" />
                <div className="mobile-nav-group-label">About &amp; Documentation</div>
                <button
                  type="button"
                  className={`mobile-nav-item ${route.view === 'sources' ? 'active' : ''}`}
                  onClick={() => navigate({ view: 'sources' })}
                >
                  <FileText size={17} />
                  <span>Data Sources &amp; Downloads</span>
                </button>
                <button
                  type="button"
                  className={`mobile-nav-item ${route.view === 'methodology' ? 'active' : ''}`}
                  onClick={() => navigate({ view: 'methodology' })}
                >
                  <BookOpen size={17} />
                  <span>Methodology &amp; Quality Checks</span>
                </button>
                <a className="mobile-nav-item" href="/docs">
                  <Code2 size={17} />
                  <span>API &amp; MCP Docs</span>
                </a>
                <button
                  type="button"
                  className={`mobile-nav-item ${route.view === 'about' ? 'active' : ''}`}
                  onClick={() => navigate({ view: 'about' })}
                >
                  <Info size={17} />
                  <span>About audits.bettergov.ph</span>
                </button>
                <a className="mobile-nav-item" href="/api/v1/openapi.json">
                  <Code2 size={17} />
                  <span>OpenAPI 3.1 Spec</span>
                </a>
              </div>
              <div className="mobile-nav-meta">
                {overview ? `${fmtInt(overview.entityCount)} Localities · 29 NGA Years (1997–2025)` : 'Loading archive...'}
              </div>
            </nav>
          </>
        )}
      </header>

      {/* Hero Masthead on Unified Home, National & Local Overviews */}
      {route.view === 'home' && (
        <section className="ed-masthead">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>Republic of the Philippines · Commission on Audit Archive</span>
              <span>
                National (CY 1997–2025) &amp; Local (CY 2002–2025) · {sourcesData?.summary.totalPdfs ?? 100} Verified PDFs
              </span>
            </div>
            <h1 className="ed-masthead-title">
              National and LGU Financial Audit Reports
            </h1>
            <p className="ed-masthead-lede">
              Explore nearly three decades of audited financial statements, budget execution, and COA audit findings
              across Philippine National Government Departments and Local Government Units.
            </p>

            <div className="locality-hero-search">
              <UnifiedSearch
                departments={ngaDepartments}
                directory={directory}
                onSelectDepartment={(slug) => navigate({ view: 'nga-department', slug })}
                onSelectLgu={(slug) => openLgu(slug)}
              />
              {(popularDeptPills.length > 0 || quickJumpPills.length > 0) && (
                <div className="quick-pills">
                  <span className="mono" style={{ fontSize: 10.5, letterSpacing: '0.1em', textTransform: 'uppercase', opacity: 0.85 }}>
                    Quick jump:
                  </span>
                  {popularDeptPills.slice(0, 4).map((p) => (
                    <button
                      key={`home-nga-${p.slug}`}
                      type="button"
                      className="quick-pill"
                      onClick={() => navigate({ view: 'nga-department', slug: p.slug })}
                    >
                      {p.label}
                    </button>
                  ))}
                  {quickJumpPills.slice(0, 4).map((p) => (
                    <button
                      key={`home-lgu-${p.slug}`}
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

      {route.view === 'nga-overview' && (
        <section className="ed-masthead">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>Republic of the Philippines · Commission on Audit Archive</span>
              <span>CY 1997–2025 · 53 Audit Volumes Normalized</span>
            </div>
            <h1 className="ed-masthead-title">
              National Government Financial Reports
            </h1>
            <p className="ed-masthead-lede">
              Explore reconstructed Balance Sheets, Statements of Financial Performance, Budget Execution (SAAODB),
              Attached Agency Schedules, and Audit Opinions across Philippine National Government Departments.
            </p>

            <div className="locality-hero-search">
              <DepartmentSearch
                departments={ngaDepartments}
                onSelect={(slug) => navigate({ view: 'nga-department', slug })}
              />
              {popularDeptPills.length > 0 && (
                <div className="quick-pills">
                  <span className="mono" style={{ fontSize: 10.5, letterSpacing: '0.1em', textTransform: 'uppercase', opacity: 0.85 }}>
                    Popular:
                  </span>
                  {popularDeptPills.map((p) => (
                    <button
                      key={p.slug}
                      type="button"
                      className="quick-pill"
                      onClick={() => navigate({ view: 'nga-department', slug: p.slug })}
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

      {route.view === 'overview' && (
        <section className="ed-masthead">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>Republic of the Philippines · Commission on Audit Archive</span>
              <span>CY 2002–2025 · 47 Audit Volumes Normalized</span>
            </div>
            <h1 className="ed-masthead-title">
              Local Government Financial Reports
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

      {route.view === 'nga-departments' && (
        <section className="ed-masthead">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>Republic of the Philippines · Commission on Audit Archive</span>
              <span>
                {ngaDepartments.length > 0
                  ? `${ngaDeptCounts.activeCount} Active CY 2025 · ${ngaDeptCounts.historicalCount} Historical Entities (CY 2001–2025)`
                  : 'CY 2001–2025 · National Government Departments'}
              </span>
            </div>
            <h1 className="ed-masthead-title">
              National Government Departments
            </h1>
            <p className="ed-masthead-lede">
              Select any Executive, Legislative, Judicial, Constitutional Department, or State University aggregate to open
              its dedicated multi-year financial statements, attached agencies, COA audit opinions, findings, and
              prior-year recommendations.
            </p>
          </div>
        </section>
      )}

      {route.view === 'nga-year' && (
        <section className="ed-masthead">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>Republic of the Philippines · Commission on Audit Archive</span>
              <span>CY {route.year} National Government Annual Financial Report</span>
            </div>
            <h1 className="ed-masthead-title">
              National Government — CY {route.year} Financial Report
            </h1>
            <p className="ed-masthead-lede">
              Consolidated financial statements, budget execution (SAAODB), attached agency schedules, audit opinions,
              findings, and prior-year recommendations for CY {route.year}.
            </p>
          </div>
        </section>
      )}

      {route.view === 'year' && (
        <section className="ed-masthead">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>Republic of the Philippines · Commission on Audit Archive</span>
              <span>CY {route.year} Local Government Annual Financial Report</span>
            </div>
            <h1 className="ed-masthead-title">
              Local Government — CY {route.year} Financial Report
            </h1>
            <p className="ed-masthead-lede">
              Consolidated balance sheets, statements of financial performance, barangay aggregates, and audit opinions
              across Philippine Provinces, Cities, and Municipalities for CY {route.year}.
            </p>
          </div>
        </section>
      )}

      {route.view === 'nga-department' && (
        <section className="ed-masthead" data-entity-hero="nga-department">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>Republic of the Philippines · Commission on Audit Archive</span>
              <span>
                {activeNgaDeptEntry
                  ? `${activeNgaDeptEntry.code} · ${activeNgaDeptEntry.category} · ${activeNgaDeptEntry.yearsCount} Fiscal Years (${activeNgaDeptEntry.firstYear}–${activeNgaDeptEntry.latestYear})`
                  : `National Government Department · ${route.slug.toUpperCase()}`}
              </span>
            </div>
            <h1 className="ed-masthead-title">
              {activeNgaDeptEntry?.name ?? route.slug.toUpperCase()}
            </h1>
            <p className="ed-masthead-lede">
              Longitudinal balance sheets, income &amp; expenses, cash flows, SAAODB budget execution, attached agency
              schedules, and COA audit oversight for{' '}
              <strong>{activeNgaDeptEntry?.name ?? route.slug.toUpperCase()}</strong>
              {activeNgaDeptEntry ? ` (${activeNgaDeptEntry.code})` : ''}.
            </p>
          </div>
        </section>
      )}

      {route.view === 'lgu' && (
        <section className="ed-masthead" data-entity-hero="lgu">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>Republic of the Philippines · Commission on Audit Archive</span>
              <span>
                {activeLguEntry
                  ? [
                      fmtTierLabel(activeLguEntry.type),
                      activeLguEntry.province || null,
                      activeLguEntry.region,
                      activeLguEntry.psgc ? `PSGC ${activeLguEntry.psgc}` : 'Historical Entity',
                      `${activeLguEntry.yearsCount} Fiscal Years`,
                    ]
                      .filter(Boolean)
                      .join(' · ')
                  : `Local Government Unit · ${route.slug}`}
              </span>
            </div>
            <h1 className="ed-masthead-title">
              {activeLguEntry
                ? activeLguEntry.type === 'province'
                  ? `Province of ${activeLguEntry.name}`
                  : activeLguEntry.name
                : route.slug}
            </h1>
            <p className="ed-masthead-lede">
              Longitudinal balance sheets, income &amp; expenses, cash flows, barangay aggregates, and COA audit
              oversight for{' '}
              <strong>
                {activeLguEntry
                  ? activeLguEntry.type === 'province'
                    ? `Province of ${activeLguEntry.name}`
                    : activeLguEntry.name
                  : route.slug}
              </strong>
              {activeLguEntry?.province ? `, ${activeLguEntry.province}` : ''}
              {activeLguEntry?.region ? ` (${activeLguEntry.region})` : ''}
              {activeLguEntry?.pop ? ` · 2024 Pop. ${fmtInt(activeLguEntry.pop)}` : ''}
              {activeLguEntry?.latestOpinion ? ` · Latest Opinion: ${activeLguEntry.latestOpinion}` : ''}.
            </p>
          </div>
        </section>
      )}

      {route.view === 'sources' && (
        <section className="ed-masthead">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>Republic of the Philippines · Commission on Audit Archive</span>
              <span>
                {sourcesData
                  ? `${sourcesData.summary.totalPdfs} Published PDFs · ${sourcesData.summary.totalPdfSizeLabel} · SHA-256 Verified`
                  : 'CY 1997–2025 · Official COA Source Documents'}
              </span>
            </div>
            <h1 className="ed-masthead-title">
              Data Sources &amp; Downloads
            </h1>
            <p className="ed-masthead-lede">
              Every official National Government (CY 1997–2025) and Local Government (CY 2002–2025) Commission on Audit
              Annual Financial Report PDF behind this portal, complete with SHA-256 checksums, page spot-checks, and
              open JSON &amp; CSV exports.
            </p>
          </div>
        </section>
      )}

      {route.view === 'methodology' && (
        <section className="ed-masthead">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>Republic of the Philippines · Commission on Audit Archive</span>
              <span>
                {sourcesData
                  ? `${sourcesData.summary.totalChecks} Automated Cross-Checks · ${sourcesData.summary.checksExact} Exact · ${sourcesData.summary.checksWarn} Warnings`
                  : 'Extraction, Normalization & Quality Audit'}
              </span>
            </div>
            <h1 className="ed-masthead-title">
              Methodology &amp; Quality Checks
            </h1>
            <p className="ed-masthead-lede">
              How financial tables and audit findings were extracted across Pre-NGAS, NGAS, PPSAS, and IPSAS regimes,
              and how {sourcesData?.summary.totalChecks ?? 181} automated cross-checks prove provenance and arithmetic
              integrity across all {sourcesData?.summary.totalPdfs ?? 100} source PDFs.
            </p>
          </div>
        </section>
      )}

      {route.view === 'about' && (
        <section className="ed-masthead">
          <div className="ed-masthead-inner">
            <div className="ed-masthead-meta">
              <span>audits.bettergov.ph · Open Civic Public Finance Archive</span>
              <span>National (1997–2025) &amp; Local (2002–2025)</span>
            </div>
            <h1 className="ed-masthead-title">
              About the Philippine Public Audits Explorer
            </h1>
            <p className="ed-masthead-lede">
              An open-data civic initiative by BetterGov.ph making nearly three decades of Commission on Audit (COA)
              Annual Financial Reports searchable, downloadable, and machine-readable across both National Government
              Agencies (NGAs) and Local Government Units (LGUs).
            </p>
          </div>
        </section>
      )}

      {/* Main Content */}
      <main className="app-main">
        {route.view === 'home' ? (
          <HomePage
            overview={overview}
            ngaDepartments={ngaDepartments}
            sourcesData={sourcesData}
            loadNgaOverview={loadNgaOverview}
            onOpenNgaOverview={() => navigate({ view: 'nga-overview' })}
            onOpenNgaDepartments={() => navigate({ view: 'nga-departments' })}
            onOpenNgaDepartment={(slug) => navigate({ view: 'nga-department', slug })}
            onOpenNgaYear={(yr) => navigate({ view: 'nga-year', year: yr })}
            onOpenLguOverview={() => navigate({ view: 'overview' })}
            onOpenLguDirectory={() => navigate({ view: 'directory' })}
            onOpenLguRegions={() => navigate({ view: 'regions' })}
            onOpenLguYear={(yr) => openYear(yr)}
            onOpenLguOpinions={() => navigate({ view: 'opinions' })}
            onOpenLgu={(slug) => openLgu(slug)}
            onOpenSources={() => navigate({ view: 'sources' })}
            onOpenMethodology={() => navigate({ view: 'methodology' })}
          />
        ) : route.view === 'nga-overview' ? (
          <NgaOverviewPage
            loadNgaOverview={loadNgaOverview}
            loadNgaYear={loadNgaYear}
            onOpenYear={(yr) => navigate({ view: 'nga-year', year: yr })}
            onOpenDepartments={() => navigate({ view: 'nga-departments' })}
            onOpenDepartment={(slug, yr) => navigate({ view: 'nga-department', slug, year: yr })}
            onJumpMethodology={() => navigate({ view: 'methodology' })}
          />
        ) : route.view === 'nga-departments' ? (
          <NgaDepartmentsPage
            loadNgaDepartments={loadNgaDepartments}
            onOpenDepartment={(slug, yr) => navigate({ view: 'nga-department', slug, year: yr })}
          />
        ) : route.view === 'nga-department' ? (
          <NgaDepartmentPage
            slug={route.slug}
            initialYear={route.year}
            loadNgaDepartmentDossier={loadNgaDepartmentDossier}
            onBack={() => navigate({ view: 'nga-departments' })}
          />
        ) : route.view === 'nga-year' ? (
          <NgaYearPage
            year={route.year}
            loadNgaYear={loadNgaYear}
            onSelectYear={(yr) => navigate({ view: 'nga-year', year: yr })}
            onOpenDepartment={(slug, yr) => navigate({ view: 'nga-department', slug, year: yr })}
            onSwitchToLgu={() => navigate({ view: 'overview' })}
          />
        ) : route.view === 'sources' ? (
          <SourcesTab
            data={sourcesData}
            loading={loadingSources}
            onOpenNgaYear={(yr) => navigate({ view: 'nga-year', year: yr })}
            onOpenLguYear={(yr) => openYear(yr)}
            onOpenMethodology={() => navigate({ view: 'methodology' })}
          />
        ) : route.view === 'methodology' ? (
          <MethodologyTab
            data={sourcesData}
            loading={loadingSources}
            onOpenSources={() => navigate({ view: 'sources' })}
            onOpenNgaYear={(yr) => navigate({ view: 'nga-year', year: yr })}
            onOpenLguYear={(yr) => openYear(yr)}
          />
        ) : route.view === 'about' ? (
          <AboutTab
            onOpenNational={() => navigate({ view: 'nga-overview' })}
            onOpenLgu={() => navigate({ view: 'overview' })}
            onOpenMethodology={() => navigate({ view: 'methodology' })}
          />
        ) : (
          <>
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
              </>
            )}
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
                Open civic public-finance explorer reconstructing Commission on Audit (COA) Annual Financial Reports for National Government Agencies (CY 1997–2025) and Local Governments (CY 2002–2025).
              </p>
            </div>
            <div>
              <div className="eyebrow" style={{ color: 'rgba(255,255,255,0.65)', marginBottom: 10 }}>
                Explore
              </div>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'nga-overview' })}>National (NGA) Overview</button>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'nga-departments' })}>National Departments Directory</button>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'nga-year', year: activeNgaYear })}>National By Year (CY {activeNgaYear})</button>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'overview' })}>Local (LGU) Overview</button>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'directory' })}>LGU Directory</button>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'regions' })}>18 Philippine Regions</button>
            </div>
            <div>
              <div className="eyebrow" style={{ color: 'rgba(255,255,255,0.65)', marginBottom: 10 }}>
                Documentation &amp; Data
              </div>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'sources' })}>Data Sources &amp; Checksums</button>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'methodology' })}>Methodology &amp; Quality Checks</button>
              <button type="button" className="ed-footer-link" onClick={() => navigate({ view: 'about' })}>About audits.bettergov.ph</button>
              <button type="button" className="ed-footer-link" onClick={() => openYear(2025)}>Latest LGU Report: CY 2025</button>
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

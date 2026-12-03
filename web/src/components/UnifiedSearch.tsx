import { useEffect, useMemo, useRef, useState } from 'react';
import { Search, X } from 'lucide-react';
import type { DirectoryEntry, NgaDepartmentIndexEntry } from '../types';
import { fmtPhpCompact, fmtTierLabel, tierBadgeClass } from '../utils/format';

interface Props {
  departments: NgaDepartmentIndexEntry[];
  directory: DirectoryEntry[];
  onSelectDepartment: (slug: string) => void;
  onSelectLgu: (slug: string) => void;
  placeholder?: string;
  compact?: boolean;
}

type UnifiedMatch =
  | { kind: 'nga'; score: number; dept: NgaDepartmentIndexEntry }
  | { kind: 'lgu'; score: number; lgu: DirectoryEntry };

export function UnifiedSearch({
  departments,
  directory,
  onSelectDepartment,
  onSelectLgu,
  placeholder = 'Search any National Department (DPWH, DepEd, DOH) or Locality (Makati, Cebu, Iloilo)...',
  compact = false,
}: Props) {
  const [query, setQuery] = useState('');
  const [open, setOpen] = useState(false);
  const [hiIdx, setHiIdx] = useState(0);
  const wrapRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  const matches = useMemo<UnifiedMatch[]>(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    const tokens = q.split(/\s+/).filter(Boolean);
    const scored: UnifiedMatch[] = [];

    for (const dept of departments) {
      const hay = `${dept.code} ${dept.name} ${dept.category}`.toLowerCase();
      if (!tokens.every((t) => hay.includes(t))) continue;
      let score = 0;
      const lcCode = dept.code.toLowerCase();
      const lcName = dept.name.toLowerCase();
      if (lcCode === q || lcName === q) score += 1100;
      else if (lcCode.startsWith(q) || lcName.startsWith(q)) score += 500;
      if (dept.isActive) score += 120;
      const scaleVal = dept.latestAllotments ?? dept.latestAssets ?? 0;
      score += Math.min(45, scaleVal / 1e11);
      scored.push({ kind: 'nga', score, dept });
    }

    for (const lgu of directory) {
      const hay = `${lgu.name} ${lgu.province} ${lgu.region} ${lgu.psgc ?? ''}`.toLowerCase();
      if (!tokens.every((t) => hay.includes(t))) continue;
      let score = 0;
      const lcName = lgu.name.toLowerCase();
      if (lcName === q) score += 1000;
      else if (lcName.startsWith(q)) score += 400;
      if (lgu.type === 'city' || lgu.type === 'province') score += 50;
      score += Math.min(40, (lgu.latestAssets ?? 0) / 1e10);
      scored.push({ kind: 'lgu', score, lgu });
    }

    scored.sort((a, b) => b.score - a.score);
    return scored.slice(0, 14);
  }, [departments, directory, query]);

  const choose = (item: UnifiedMatch) => {
    setOpen(false);
    setQuery('');
    if (item.kind === 'nga') {
      onSelectDepartment(item.dept.slug);
    } else {
      onSelectLgu(item.lgu.slug);
    }
  };

  return (
    <div className="search-dropdown-wrap" ref={wrapRef}>
      <div className="search-dropdown-input-wrap">
        <Search size={compact ? 15 : 18} className="search-dropdown-icon" />
        <input
          type="text"
          className={`search-dropdown-input ${compact ? 'compact' : ''}`}
          value={query}
          placeholder={placeholder}
          aria-label="Search Philippine National Departments or Localities"
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setQuery(e.target.value);
            setHiIdx(0);
            setOpen(true);
          }}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') {
              e.preventDefault();
              setHiIdx((i) => Math.min(matches.length - 1, i + 1));
            } else if (e.key === 'ArrowUp') {
              e.preventDefault();
              setHiIdx((i) => Math.max(0, i - 1));
            } else if (e.key === 'Enter' && matches[hiIdx]) {
              e.preventDefault();
              choose(matches[hiIdx]);
            } else if (e.key === 'Escape') {
              setOpen(false);
            }
          }}
        />
        {query && (
          <button
            type="button"
            className="search-clear-btn"
            aria-label="Clear search"
            onClick={() => {
              setQuery('');
              setOpen(false);
            }}
          >
            <X size={15} />
          </button>
        )}
      </div>

      {open && query.trim().length > 0 && (
        <div className="search-dropdown-menu" role="listbox">
          {matches.length === 0 ? (
            <div style={{ padding: '14px 16px', color: 'var(--ed-ink-3)', fontSize: 13 }}>
              No National Departments or Localities matching &ldquo;{query.trim()}&rdquo;.
            </div>
          ) : (
            matches.map((m, idx) => {
              if (m.kind === 'nga') {
                const d = m.dept;
                const hasAllot = d.latestAllotments != null;
                const val = hasAllot ? d.latestAllotments : d.latestAssets;
                return (
                  <button
                    key={`nga-${d.slug}`}
                    type="button"
                    role="option"
                    aria-selected={idx === hiIdx}
                    className={`search-dropdown-item ${idx === hiIdx ? 'highlighted' : ''}`}
                    onClick={() => choose(m)}
                  >
                    <div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                        <span className="cell-primary">{d.name}</span>
                        <span className="badge badge-nga">{d.code}</span>
                        <span className="badge badge-other">NGA</span>
                      </div>
                      <div className="cell-secondary">
                        National Department · {d.category} · {d.firstYear}–{d.latestYear}
                      </div>
                    </div>
                    <div className="num" style={{ fontSize: 12, color: 'var(--ed-navy-ink)', fontWeight: 600 }}>
                      {fmtPhpCompact(val)}
                      <div style={{ fontSize: 10.5, fontWeight: 400, color: 'var(--ed-ink-3)' }}>
                        FY {d.latestYear} {hasAllot ? 'Allotments' : 'Assets'}
                      </div>
                    </div>
                  </button>
                );
              }

              const l = m.lgu;
              return (
                <button
                  key={`lgu-${l.slug}`}
                  type="button"
                  role="option"
                  aria-selected={idx === hiIdx}
                  className={`search-dropdown-item ${idx === hiIdx ? 'highlighted' : ''}`}
                  onClick={() => choose(m)}
                >
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span className="cell-primary">{l.name}</span>
                      <span className={tierBadgeClass(l.type)}>{fmtTierLabel(l.type)}</span>
                      {l.cityClass && <span className="badge badge-other">{l.cityClass}</span>}
                    </div>
                    <div className="cell-secondary">
                      Local Gov · {l.province ? `${l.province} · ` : ''}{l.region} · {l.yearsCount} yrs reported
                    </div>
                  </div>
                  <div className="num" style={{ fontSize: 12, color: 'var(--ed-navy-ink)', fontWeight: 600 }}>
                    {fmtPhpCompact(l.latestAssets)}
                    <div style={{ fontSize: 10.5, fontWeight: 400, color: 'var(--ed-ink-3)' }}>
                      FY {l.latestYear} Assets
                    </div>
                  </div>
                </button>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}

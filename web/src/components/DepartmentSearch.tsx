import { useEffect, useMemo, useRef, useState } from 'react';
import { Search, X } from 'lucide-react';
import type { NgaDepartmentIndexEntry } from '../types';
import { fmtPhpCompact } from '../utils/format';

interface Props {
  departments: NgaDepartmentIndexEntry[];
  onSelect: (slug: string) => void;
  placeholder?: string;
  compact?: boolean;
}

export function DepartmentSearch({
  departments,
  onSelect,
  placeholder = 'Search any National Department or Agency group (e.g. DepEd, DPWH, DOH, DOF, SUCs)...',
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

  const matches = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return [];
    const tokens = q.split(/\s+/).filter(Boolean);
    const scored: { item: NgaDepartmentIndexEntry; score: number }[] = [];

    for (const item of departments) {
      const hay = `${item.code} ${item.name} ${item.category}`.toLowerCase();
      if (!tokens.every((t) => hay.includes(t))) continue;
      let score = 0;
      const lowerCode = item.code.toLowerCase();
      const lowerName = item.name.toLowerCase();
      if (lowerCode === q || lowerName === q) score += 1000;
      else if (lowerCode.startsWith(q) || lowerName.startsWith(q)) score += 450;
      if (item.isActive) score += 100;
      const scaleVal = item.latestAllotments ?? item.latestAssets ?? 0;
      score += Math.min(40, scaleVal / 1e11);
      scored.push({ item, score });
    }

    scored.sort((a, b) => b.score - a.score);
    return scored.slice(0, 12).map((s) => s.item);
  }, [departments, query]);

  const choose = (slug: string) => {
    setOpen(false);
    setQuery('');
    onSelect(slug);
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
          aria-label="Search Philippine National Government Departments"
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
              choose(matches[hiIdx].slug);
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
              No departments matching &ldquo;{query.trim()}&rdquo;.
            </div>
          ) : (
            matches.map((d, idx) => {
              const hasAllot = d.latestAllotments != null;
              const metricVal = hasAllot ? d.latestAllotments : d.latestAssets;
              return (
                <button
                  key={d.slug}
                  type="button"
                  role="option"
                  aria-selected={idx === hiIdx}
                  className={`search-dropdown-item ${idx === hiIdx ? 'highlighted' : ''}`}
                  onClick={() => choose(d.slug)}
                >
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                      <span className="cell-primary">{d.name}</span>
                      <span className="badge badge-nga">{d.code}</span>
                    </div>
                    <div className="cell-secondary">
                      {d.category} · {d.firstYear}–{d.latestYear}
                      {!d.isActive ? ' · Historical' : ''}
                    </div>
                  </div>
                  <div className="num" style={{ fontSize: 12, color: 'var(--ed-navy-ink)', fontWeight: 600 }}>
                    {fmtPhpCompact(metricVal)}
                    <div style={{ fontSize: 10.5, fontWeight: 400, color: 'var(--ed-ink-3)' }}>
                      FY {d.latestYear} {hasAllot ? 'Allotments' : 'Assets'}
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

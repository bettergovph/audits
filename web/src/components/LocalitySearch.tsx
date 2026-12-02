import { useEffect, useMemo, useRef, useState } from 'react';
import { Search, X } from 'lucide-react';
import type { DirectoryEntry } from '../types';
import { fmtPhpCompact, fmtTierLabel, tierBadgeClass } from '../utils/format';

interface Props {
  directory: DirectoryEntry[];
  onSelect: (slug: string) => void;
  placeholder?: string;
  compact?: boolean;
  excludeSlug?: string;
}

export function LocalitySearch({
  directory,
  onSelect,
  placeholder = 'Search any Province, City, Municipality, or PSGC code (e.g. Makati, Cebu, Baguio, Sigay)...',
  compact = false,
  excludeSlug,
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
    const scored: { item: DirectoryEntry; score: number }[] = [];

    for (const item of directory) {
      if (excludeSlug && item.slug === excludeSlug) continue;
      const hay = `${item.name} ${item.province} ${item.region} ${item.psgc ?? ''}`.toLowerCase();
      if (!tokens.every((t) => hay.includes(t))) continue;
      let score = 0;
      const lowerName = item.name.toLowerCase();
      if (lowerName === q) score += 1000;
      else if (lowerName.startsWith(q)) score += 400;
      if (item.type === 'city' || item.type === 'province') score += 50;
      score += Math.min(40, (item.latestAssets ?? 0) / 1e10);
      scored.push({ item, score });
    }

    scored.sort((a, b) => b.score - a.score);
    return scored.slice(0, 14).map((s) => s.item);
  }, [directory, query, excludeSlug]);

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
          aria-label="Search Philippine localities"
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
              No localities matching &ldquo;{query.trim()}&rdquo;.
            </div>
          ) : (
            matches.map((m, idx) => (
              <button
                key={m.slug}
                type="button"
                role="option"
                aria-selected={idx === hiIdx}
                className={`search-dropdown-item ${idx === hiIdx ? 'highlighted' : ''}`}
                onClick={() => choose(m.slug)}
              >
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span className="cell-primary">{m.name}</span>
                    <span className={tierBadgeClass(m.type)}>{fmtTierLabel(m.type)}</span>
                    {m.cityClass && <span className="badge badge-other">{m.cityClass}</span>}
                  </div>
                  <div className="cell-secondary">
                    {m.province ? `${m.province} · ` : ''}
                    {m.region}
                    {m.psgc ? ` · PSGC ${m.psgc}` : ''} · {m.yearsCount} yrs reported
                  </div>
                </div>
                <div className="num" style={{ fontSize: 12, color: 'var(--ed-navy-ink)', fontWeight: 600 }}>
                  {fmtPhpCompact(m.latestAssets)}
                  <div style={{ fontSize: 10.5, fontWeight: 400, color: 'var(--ed-ink-3)' }}>
                    FY {m.latestYear} Assets
                  </div>
                </div>
              </button>
            ))
          )}
        </div>
      )}
    </div>
  );
}

import type { AuditOpinion, LguType } from '../types';

export function fmtPhpCompact(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  const sign = v < 0 ? '-' : '';
  const abs = Math.abs(v);
  if (abs >= 1e12) return `${sign}₱${(abs / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `${sign}₱${(abs / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${sign}₱${(abs / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${sign}₱${(abs / 1e3).toFixed(1)}K`;
  return `${sign}₱${abs.toFixed(0)}`;
}

export function fmtPhpExact(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  const abs = Math.abs(v).toLocaleString('en-PH', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return v < 0 ? `(₱${abs})` : `₱${abs}`;
}

export function fmtPhpStatement(v: number | null | undefined, compact: boolean): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  return compact ? fmtPhpCompact(v) : fmtPhpExact(v);
}

export function fmtInt(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  return Math.round(v).toLocaleString('en-PH');
}

export function fmtPct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  return `${v.toFixed(digits)}%`;
}

export function fmtDelta(curr: number | null | undefined, prev: number | null | undefined): string {
  if (curr === null || curr === undefined || prev === null || prev === undefined || prev === 0) {
    return '—';
  }
  const pct = ((curr - prev) / Math.abs(prev)) * 100;
  const sign = pct > 0 ? '+' : '';
  return `${sign}${pct.toFixed(1)}%`;
}

export function fmtTierLabel(type: LguType | string): string {
  switch (type) {
    case 'province':
      return 'Province';
    case 'city':
      return 'City';
    case 'municipality':
      return 'Municipality';
    default:
      return type;
  }
}

export function tierBadgeClass(type: LguType | string): string {
  switch (type) {
    case 'province':
      return 'badge badge-nga';
    case 'city':
      return 'badge badge-gocc';
    case 'municipality':
      return 'badge badge-suc';
    default:
      return 'badge badge-other';
  }
}

export function opinionBadgeClass(opinion: AuditOpinion | string | null | undefined): string {
  switch (opinion) {
    case 'Unmodified':
      return 'badge op-unmodified';
    case 'Qualified':
      return 'badge op-qualified';
    case 'Adverse':
      return 'badge op-adverse';
    case 'Disclaimer':
      return 'badge op-disclaimer';
    default:
      return 'badge op-notaudited';
  }
}

export function downloadCsv(filename: string, headers: string[], rows: (string | number | null | undefined)[][]): void {
  const esc = (cell: string | number | null | undefined): string => {
    if (cell === null || cell === undefined) return '';
    const s = String(cell);
    if (/[",\n\r]/.test(s)) return `"${s.replace(/"/g, '""')}"`;
    return s;
  };
  const lines = [headers.map(esc).join(','), ...rows.map((r) => r.map(esc).join(','))];
  const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

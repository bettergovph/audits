/**
 * Cloudflare R2 open-data archive URL builder.
 *
 * Configure VITE_R2_BASE_URL in .env / deployment environment once CSVs,
 * SQLite database, and audit manifests are uploaded via ./scripts/upload_to_r2.sh.
 */
export function getR2BaseUrl(fallback = 'https://lgu-audit-assets.bettergov.ph'): string {
  const configured = (import.meta.env.VITE_R2_BASE_URL as string | undefined)?.trim();
  const base = configured && configured.length > 0 ? configured : fallback;
  return base.replace(/\/+$/, '');
}

export function buildR2Url(r2Key: string, fallbackBase?: string): string {
  const base = getR2BaseUrl(fallbackBase);
  const cleanKey = r2Key.replace(/^\/+/, '');
  return `${base}/${cleanKey}`;
}

export function isCustomR2Configured(): boolean {
  const configured = (import.meta.env.VITE_R2_BASE_URL as string | undefined)?.trim();
  return Boolean(configured && configured.length > 0);
}

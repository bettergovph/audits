/**
 * Cloudflare R2 asset URL builder for audits.bettergov.ph.
 */
export function getR2BaseUrl(fallback = 'https://audits-assets.bettergov.ph'): string {
  const configured = (import.meta.env.VITE_R2_BASE_URL as string | undefined)?.trim();
  const base = configured && configured.length > 0 ? configured : fallback;
  return base.replace(/\/+$/, '');
}

export function buildR2Url(r2Key: string, fallbackBase?: string): string {
  const base = getR2BaseUrl(fallbackBase);
  const cleanKey = r2Key.replace(/^\/+/, '');
  return `${base}/${cleanKey}`;
}

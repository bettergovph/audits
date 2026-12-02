import { handlePublicApi, type Env } from './api';
import { handleMcp } from './mcp';
import { handleDocs } from './docs';

function applySecurityHeaders(headers: Headers): void {
  headers.set('X-Content-Type-Options', 'nosniff');
  headers.set('X-Frame-Options', 'DENY');
  headers.set('Referrer-Policy', 'strict-origin-when-cross-origin');
  headers.set('Permissions-Policy', 'camera=(), microphone=(), geolocation=()');
  // TODO(security): style-src includes 'unsafe-inline' because Recharts components
  // use inline style attributes; script-src remains strictly 'self'.
  headers.set(
    'Content-Security-Policy',
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self' https://lgu-audit-assets.bettergov.ph; frame-ancestors 'none'; object-src 'none'; base-uri 'self';"
  );
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);

    if (url.pathname === '/api/v1' || url.pathname.startsWith('/api/v1/')) {
      return handlePublicApi(request, env);
    }
    if (url.pathname === '/mcp' || url.pathname === '/mcp/') {
      return handleMcp(request, env);
    }
    if (url.pathname === '/docs' || url.pathname === '/docs/') {
      return handleDocs(request);
    }

    if (request.method !== 'GET' && request.method !== 'HEAD') {
      return new Response('Method Not Allowed', {
        status: 405,
        headers: { Allow: 'GET, HEAD', 'X-Content-Type-Options': 'nosniff' },
      });
    }

    const assetResponse = await env.ASSETS.fetch(request);
    const out = new Response(assetResponse.body, assetResponse);
    applySecurityHeaders(out.headers);
    return out;
  },
};

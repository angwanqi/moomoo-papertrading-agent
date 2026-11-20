import { requireUser, UserContextError } from './auth.mjs';
export function createHandler(service, config, { local = false } = {}) {
  const json = (data, status = 200) => new Response(JSON.stringify(data), { status, headers: {
    'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
  } });
  return async request => {
    if (request.method !== 'GET') return json({ ok: false, error: 'read_only' }, 405);
    const url = new URL(request.url);
    if ([...url.searchParams.keys()].some(key => key !== 'action') || url.searchParams.get('action') !== 'dashboard') return json({ ok: false, error: 'not_found' }, 404);
    // The deployed entry never enables local mode. Gateway access remains private.
    if (!local) {
      try {
        const user = requireUser(request);
        if (user.site_id !== config.siteId) return json({ ok: false, error: 'access_denied' }, 403);
      } catch (error) {
        return json({ ok: false, error: error instanceof UserContextError ? error.code : 'access_denied' }, error instanceof UserContextError ? error.status : 403);
      }
    }
    try { return json(await service.get()); }
    catch { return json({ ok: false, error: 'qca_unavailable' }, 503); }
  };
}

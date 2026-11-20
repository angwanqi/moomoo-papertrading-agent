// Read-only projection of the challenge desk. No broker calls or QCA writes.
export const ACCOUNT = '5829751';
const ACCOUNT_TITLE = 'Moomoo x Qoder AI Paper Trading Agent Challenge';
const ACTIVE = new Set(['running', 'starting', 'pending', 'rescheduling', 'requires_action']);
const ROLES = { 'desk-lead': 'Coordinator', 'catalyst-scout': 'Catalysts', 'momentum-scout': 'Momentum', 'options-scout': 'Options', trader: 'Execution agent', reviewer: 'Review & reconciliation' };
export const number = value => value === null || value === undefined || value === '' || !Number.isFinite(Number(value)) ? null : Number(value);
const iso = value => Number.isFinite(Date.parse(value)) ? new Date(value).toISOString() : null;
const time = event => iso(event.processed_at || event.created_at) || '1970-01-01T00:00:00.000Z';
const text = content => typeof content === 'string' ? content : (content || []).filter(c => c?.type === 'text').map(c => c.text || '').join('\n');
export function clean(value, secrets = []) {
  let result = String(value ?? '');
  for (const secret of secrets.filter(Boolean)) result = result.split(secret).join('[redacted]');
  return result.replace(/Bearer\s+[^\s"',;]+/gi, 'Bearer [redacted]')
    .replace(/\b\d{6,}:[\w-]{30,}/g, '[redacted]')
    .replace(/(["']?[\w-]*(?:TOKEN|SECRET|PASSWORD|API[_-]?KEY|PAT)["']?\s*[=:]\s*)("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[^\s,;}]+)/gi, '$1"[redacted]"')
    .replace(/https?:\/\/[^\s"<>]*(?:token|secret|signature|credential|api_key)=[^\s"<>]*/gi, '[credential URL redacted]')
    .slice(0, 16000);
}
function sanitize(value, secrets) {
  if (typeof value === 'string') return clean(value, secrets);
  if (Array.isArray(value)) return value.map(v => sanitize(v, secrets));
  if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, sanitize(v, secrets)]));
  return value;
}
function parsedResult(event) {
  if (event.is_error) return null;
  try { const result = JSON.parse(text(event.content)); return result?.ret_code === 0 ? result : null; } catch { return null; }
}
function hasWrongAccount(value) {
  if (!value || typeof value !== 'object') return false;
  return Object.entries(value).some(([key, item]) => ['acc_id', 'account_id', 'accountId'].includes(key)
    ? String(item) !== ACCOUNT : typeof item === 'object' && hasWrongAccount(item));
}
function brokerTime(value) {
  const n = number(value);
  if (n === null) return null;
  const ms = n > 1e14 ? n / 1000 : n > 1e11 ? n : n * 1000;
  return Number.isFinite(new Date(ms).getTime()) ? new Date(ms).toISOString() : null;
}
function order(row) {
  const filledQty = number(row.cum_qty), qty = number(row.qty);
  // Numeric codes observed in this account's broker responses and corresponding run outcomes.
  const status = String(row.status) === '5' ? 'Canceled' : String(row.status) === '4' && qty > 0 && filledQty === qty ? 'Filled' : `Broker status ${row.status ?? 'unknown'}`;
  return { id: String(row.order_id), symbol: clean(row.symbol), name: clean(row.stock_name), side: String(row.side) === '1' ? 'Buy' : String(row.side) === '2' ? 'Sell' : `Side ${row.side}`,
    status, statusCode: String(row.status ?? ''), qty, filledQty, price: number(row.price), avgFillPrice: number(row.avg_fill_price),
    createdAt: brokerTime(row.create_time), updatedAt: brokerTime(row.update_time), note: clean(row.text) };
}
export function summarizeSession(session, events, secrets = []) {
  const uses = new Map(events.filter(e => ['agent.tool_use', 'agent.mcp_tool_use'].includes(e.type)).map(e => [e.id, e]));
  const main = session.agent?.name || 'unknown';
  const sorted = [...events].sort((a, b) => time(a).localeCompare(time(b)));
  const broker = [], logs = [], errors = [];
  let verified = false, summary = '';
  for (const event of sorted) {
    const at = time(event), who = event.thread_agent || main;
    const use = uses.get(event.mcp_tool_use_id || event.tool_use_id);
    if (event.type === 'agent.message') {
      const message = clean(text(event.content), secrets);
      if (who === main) summary = message;
      logs.push({ ts: at, type: 'message', agent: who, text: message });
    } else if (['agent.tool_use', 'agent.mcp_tool_use'].includes(event.type)) {
      logs.push({ ts: at, type: 'tool', agent: who, text: `Called ${clean(event.name, secrets)}` });
    } else if (event.type.endsWith('tool_result')) {
      // Deliberately exclude raw tool results/arguments and model reasoning from browser logs.
      logs.push({ ts: at, type: event.is_error ? 'error' : 'result', agent: who, text: `${clean(use?.name || 'Tool', secrets)}: ${event.is_error ? 'failed (details withheld)' : 'completed'}` });
      if (event.is_error) errors.push(`${who}: ${clean(use?.name || 'tool', secrets)} failed`);
    } else if (event.type === 'session.error') {
      errors.push('QCA reported a session error.');
      logs.push({ ts: at, type: 'error', agent: who, text: 'QCA reported a session error.' });
    } else if (event.type === 'session.thread_created') {
      logs.push({ ts: at, type: 'delegation', agent: who, text: `Delegated to ${clean(event.agent_name, secrets)}` });
    }
    if (event.type !== 'agent.mcp_tool_result' || !use) continue;
    const result = parsedResult(event);
    if (!result) continue;
    if (use.name === 'sim_trade_account_list') {
      verified = !!result.data?.accounts?.some(a => String(a.account_id) === ACCOUNT && a.account_title === ACCOUNT_TITLE);
      continue;
    }
    let args = use.input;
    if (typeof args === 'string') { try { args = JSON.parse(args); } catch { continue; } }
    if (!verified || String(args?.acc_id) !== ACCOUNT || hasWrongAccount(result.data)) continue;
    const d = result.data;
    if (use.name === 'sim_trade_cash_info' && number(d?.total_asset) !== null) {
      broker.push({ kind: 'cash', ts: at, equity: number(d.total_asset), cash: number(d.balance), marketValue: number(d.long_mv ?? d.mv),
        realizedPnl: number(d.realized_profit), unrealizedPnl: number(d.unrealized_profit) });
    } else if (use.name === 'sim_trade_position_list' && Array.isArray(d?.positions)) {
      broker.push({ kind: 'positions', ts: at, market: args.market ?? null, items: d.positions.map(p => ({ symbol: clean(p.symbol), name: clean(p.stock_name),
        qty: number(p.qty), price: number(p.cur_price), cost: number(p.cost_price), marketValue: number(p.mv), pnl: number(p.profit), pnlPct: number(p.profit_ratio) })) });
    } else if (use.name === 'sim_trade_history_order_list' && Array.isArray(d?.orders)) {
      broker.push({ kind: 'orders', ts: at, partial: true, queryComplete: result.pagination?.has_more === false,
        scope: Object.fromEntries(Object.entries(args).filter(([key]) => ['market', 'start_time', 'end_time', 'start_date', 'end_date', 'begin_time', 'page_size', 'next_key'].includes(key))),
        items: d.orders.map(order) });
    }
  }
  return sanitize({ id: session.id, agent: main, title: clean(session.title, secrets), status: session.status || 'unknown',
    start: iso(session.created_at), updatedAt: iso(session.updated_at), credits: number(session.usage?.total_credits) ?? 0,
    summary, errors, toolCalls: uses.size, logs: logs.slice(-500), logsTruncated: logs.length > 500,
    broker, children: [...new Set(sorted.filter(e => e.type === 'session.thread_created').map(e => e.agent_name).filter(Boolean))] }, secrets);
}
export function assemble({ sessions = [], agents = [], schedules = [], decisions = [], equity = [], fetchedAt = null, warnings = [], stale = false, risk = null }) {
  const samples = sessions.flatMap(s => s.broker || []).sort((a, b) => a.ts.localeCompare(b.ts));
  const latest = kind => samples.filter(s => s.kind === kind).at(-1);
  const cash = latest('cash'), positions = latest('positions'), orders = latest('orders');
  const orderMap = new Map();
  for (const sample of samples.filter(s => s.kind === 'orders')) for (const item of sample.items) orderMap.set(item.id, { ...item, observedAt: sample.ts });
  const eq = cash?.equity ?? null;
  const observed = new Map(equity.filter(p => iso(p.ts) && number(p.equity) !== null).map(p => [iso(p.ts), number(p.equity)]));
  for (const sample of samples.filter(s => s.kind === 'cash')) observed.set(sample.ts, sample.equity);
  const runs = [...sessions].sort((a, b) => (b.start || '').localeCompare(a.start || ''));
  const sumPnl = positions?.items.every(p => p.pnl !== null) ? positions.items.reduce((sum, p) => sum + p.pnl, 0) : null;
  const displayedWarnings = [...warnings];
  const validDecisions = decisions.filter(d => iso(d.ts));
  if (validDecisions.length !== decisions.length) displayedWarnings.push('Journal rows with missing or invalid timestamps were skipped.');
  if (!cash) displayedWarnings.push('No verified paper-account balance response was found in the scanned agent logs.');
  if (!positions) displayedWarnings.push('No verified paper-account position response was found.');
  if (!orders) displayedWarnings.push('No verified paper-account order-history response was found.');
  if (orders) displayedWarnings.push('Orders combine recorded history queries, which may have market/date filters. This is not a complete or live order book.');
  if (positions?.market !== null && positions?.market !== undefined) displayedWarnings.push(`Positions cover the latest agent query (market ${positions.market}); other markets may not be included.`);
  return { ok: true, fetchedAt, stale, warnings: [...new Set(displayedWarnings)],
    risk: risk ? { ...risk, observedDrawdownPct: eq === null ? null : (1 - eq / Math.max(100000, ...[...observed].filter(([ts]) => ts <= cash.ts).map(([, value]) => value))) * 100 } : null,
    account: { id: ACCOUNT, title: ACCOUNT_TITLE, currency: 'USD', equity: eq, cash: cash?.cash ?? null, marketValue: cash?.marketValue ?? null,
      pnl: eq === null ? null : eq - 100000, returnPct: eq === null ? null : (eq / 100000 - 1) * 100,
      unrealizedPnl: cash?.unrealizedPnl ?? null, unrealizedAsOf: cash?.unrealizedPnl != null ? cash.ts : null,
      realizedPnl: cash?.realizedPnl ?? null, dayPnl: null, asOf: cash?.ts ?? null },
    positions: { asOf: positions?.ts ?? null, pnl: sumPnl, market: positions?.market ?? null, items: positions?.items ?? [] },
    orders: { asOf: orders?.ts ?? null, partial: true, scope: orders?.scope ?? null, items: [...orderMap.values()].sort((a,b) => (b.createdAt || '').localeCompare(a.createdAt || '')) },
    equityHistory: [...observed.entries()].sort(([a], [b]) => a.localeCompare(b)).map(([ts, equity]) => ({ ts, equity })),
    agents: agents.map(a => {
      const own = runs.filter(r => r.agent === a.name), recent = own[0];
      const active = own.find(r => ACTIVE.has(r.status));
      const delegated = runs.find(r => (r.children || []).includes(a.name));
      return { id: a.id, name: a.name, role: ROLES[a.name] || a.description || 'Desk agent', version: a.version ?? null,
        status: a.archived_at ? 'archived' : active?.status || recent?.status || (delegated ? 'delegated' : 'not run'),
        lastRunAt: recent?.start || delegated?.start || null, credits: own.reduce((n, r) => n + r.credits, 0), runCount: own.length };
    }),
    runs: runs.map(({ broker, children, ...run }) => run),
    decisions: validDecisions.map(d => ({ ...d, ts: iso(d.ts) })).sort((a, b) => b.ts.localeCompare(a.ts)).slice(0, 500), schedules };
}
async function concurrent(items, fn, concurrency = 4) {
  let cursor = 0; const results = [];
  await Promise.all(Array.from({ length: Math.min(items.length, concurrency) }, async () => {
    while (cursor < items.length) { const index = cursor++; results[index] = await fn(items[index]); }
  }));
  return results;
}
export function createDeskService({ request, config, seed = {}, secrets = /** @type {(string | undefined)[]} */ ([]), now = () => new Date() }) {
  const sessionCache = new Map((seed.sessions || []).map(s => [s.id, s]));
  const memoryCache = new Map();
  let last = seed.dashboard || null, inflight = null, lastAttempt = 0;
  async function pages(path, maxPages = 12) {
    const rows = [], seen = new Set(); let page;
    for (let n = 0; n < maxPages; n++) {
      const result = await request(`${path}${path.includes('?') ? '&' : '?'}limit=100${page ? `&page=${encodeURIComponent(page)}` : ''}`);
      if (!Array.isArray(result?.data)) throw new Error('invalid_response');
      rows.push(...result.data);
      if (!result.has_more && !result.next_page) return rows;
      page = result.next_page;
      if (!page || seen.has(page)) throw new Error('incomplete_scan');
      seen.add(page);
    }
    throw new Error('incomplete_scan');
  }
  async function refresh() {
    const warnings = []; let stale = false;
    const all = await pages('/api/v1/cloud/sessions', 10);
    const ids = new Set(config.agents.map(a => a.id));
    const selected = all.filter(s => ids.has(s.agent?.id)).sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 80);
    if (all.filter(s => ids.has(s.agent?.id)).length > selected.length) warnings.push('Showing the latest 80 challenge runs; totals cover this window only.');
    await concurrent(selected, async s => {
      const old = sessionCache.get(s.id);
      if (old?.updatedAt === iso(s.updated_at) && !old.incomplete && !ACTIVE.has(s.status)) return;
      try {
        let events = await pages(`/api/v1/cloud/sessions/${s.id}/events?order=asc`, 40);
        events = events.map(e => ({ ...e, thread_agent: s.agent.name }));
        // IDs are opaque but must stay a single path segment; observed providers use more than one prefix.
        const allThreads = events.filter(e => e.type === 'session.thread_created' && /^[A-Za-z0-9_-]+$/.test(e.session_thread_id || ''));
        for (const thread of allThreads.slice(0, 12)) {
          const child = await pages(`/api/v1/cloud/sessions/${s.id}/threads/${thread.session_thread_id}/events?order=asc`, 20);
          events.push(...child.map(e => ({ ...e, thread_agent: thread.agent_name })));
        }
        if (allThreads.length > 12) warnings.push(`${s.agent.name}: delegated logs are capped at 12 threads.`);
        events = [...new Map(events.map(e => [e.id, e])).values()];
        sessionCache.set(s.id, summarizeSession(s, events, secrets));
      } catch {
        stale = true; warnings.push(`Could not refresh ${clean(s.agent.name)} run logs; retained the previous reading when available.`);
        if (!old) sessionCache.set(s.id, { ...summarizeSession(s, [], secrets), summary: 'Run logs are unavailable.', incomplete: true });
      }
    });
    const agents = await concurrent(config.agents, async a => {
      try { const d = await request(`/api/v1/cloud/agents/${a.id}`); return { id: a.id, name: a.name, version: d.version, archived_at: d.archived_at }; }
      catch { stale = true; warnings.push(`${a.name}: current agent configuration unavailable.`); return a; }
    });
    const schedules = (await concurrent(config.deployments, async dep => {
      try {
        const d = await request(`/api/v1/cloud/deployments/${dep.id}`);
        return { name: d.name, agent: config.agents.find(a => a.id === d.agent?.id)?.name || 'unknown', status: d.status,
          cron: d.schedule?.expression, timezone: d.schedule?.timezone, upcoming: d.schedule?.upcoming_runs_at?.slice(0, 3) || [] };
      } catch { stale = true; warnings.push(`${dep.name}: schedule status unavailable.`); return { name: dep.name, agent: 'unknown', status: 'unavailable', cron: '', timezone: '', upcoming: [] }; }
    })).filter(Boolean);
    let decisions = seed.decisions || [], equity = seed.equity || [];
    try {
      const memories = []; let after;
      for (let n = 0; n < 10; n++) {
        const d = await request(`/api/v1/cloud/memory_stores/${config.memoryStore}/memories?limit=100${after ? `&after_id=${encodeURIComponent(after)}` : ''}`);
        if (!Array.isArray(d.data)) throw new Error('invalid_response');
        memories.push(...d.data);
        if (!d.has_more) break;
        if (!d.last_id || n === 9) throw new Error('incomplete_scan');
        after = d.last_id;
      }
      const relevant = memories.filter(m => /^desk\/journal\/\d{4}-\d{2}-\d{2}\/decisions\.jsonl$/.test(m.path) || m.path === 'desk/journal/equity.csv');
      const contents = await concurrent(relevant, async m => {
        if (!/^[A-Za-z0-9_-]+$/.test(m.id)) throw new Error('invalid_response');
        const old = memoryCache.get(m.id);
        if (old?.hash === m.content_sha256) return { path: m.path, content: old.content };
        const d = await request(`/api/v1/cloud/memory_stores/${config.memoryStore}/memories/${m.id}`);
        if (typeof d.content !== 'string') throw new Error('invalid_response');
        memoryCache.set(m.id, { hash: m.content_sha256, content: d.content });
        return { path: m.path, content: d.content };
      });
      decisions = []; equity = [];
      for (const file of contents) {
        if (file.path.endsWith('.jsonl')) for (const line of file.content.split('\n').filter(Boolean)) {
          try { const d = JSON.parse(line); decisions.push({ ts: iso(d.ts), agent: clean(d.agent), symbol: clean(d.symbol), type: clean(d.type), text: clean(d.text || JSON.stringify(d.data || {}), secrets), source: 'journal' }); } catch { warnings.push('A malformed journal row was skipped.'); }
        } else {
          const rows = file.content.trim().split('\n').map(r => r.split(',')), header = rows.shift() || [];
          for (const row of rows) { const p = Object.fromEntries(header.map((h, i) => [h, row[i]])); if (iso(p.ts) && number(p.equity) !== null) equity.push({ ts: iso(p.ts), equity: number(p.equity) }); }
        }
      }
    } catch { stale = true; warnings.push('The decision journal could not be refreshed; showing the last saved journal.'); }
    const sessions = selected.map(s => sessionCache.get(s.id)).filter(Boolean);
    const dashboard = assemble({ sessions, agents, schedules, decisions, equity, fetchedAt: now().toISOString(), warnings, stale, risk: config.risk });
    last = dashboard;
    seed = { sessions, decisions, equity, dashboard };
    return dashboard;
  }
  return {
    async get() {
      if (inflight) return inflight;
      if (last && now().getTime() - lastAttempt < 55000) return last;
      lastAttempt = now().getTime();
      inflight = refresh().catch(() => {
        if (!last) throw new Error('qca_unavailable');
        last = { ...last, stale: true, warnings: [...new Set([...(last.warnings || []), 'QCA refresh failed. Values below are the last successful snapshot.'])] };
        return last;
      }).finally(() => { inflight = null; });
      return inflight;
    },
    seed: () => seed,
  };
}

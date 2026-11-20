#!/usr/bin/env node
// Run: node tools/dashboard.mjs [--port 8766] [--build] [--offline]
// Reads existing .env on the server only. Never serves the repository root.
import { readFile, writeFile, readdir, mkdir, copyFile } from 'node:fs/promises';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { dirname, resolve, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { summarizeSession, assemble, createDeskService, clean } from '../functions/desk.mjs';
import { createCloudAgentsClient } from '../functions/cloud-agents.mjs';
import { createHandler } from '../functions/handler.mjs';
const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
// Explicit public allowlist shared by local preview and hosted packaging.
const staticFiles = ['index.html', 'dashboard.css', 'dashboard.js', 'appearance.js',
  'assets/qoder-mark.svg', 'assets/qoder-wordmark-a.png', 'assets/qoder-wordmark-b.png',
  'assets/qoder-duck.png', 'assets/qoder-duck-night.png'];
const load = async (path, fallback) => { try { return JSON.parse(await readFile(join(root, path), 'utf8')); } catch { return fallback; } };
try {
  for (const line of (await readFile(join(root, '.env'), 'utf8')).split('\n')) {
    const m = line.match(/^(?:export\s+)?([A-Z_][A-Z0-9_]*)=(.*)$/);
    if (m && process.env[m[1]] === undefined) process.env[m[1]] = m[2].trim().replace(/^(['"])(.*)\1$/, '$2');
  }
} catch { /* The existing environment can supply QODER_PAT instead. */ }
const secrets = ['QODER_PAT', 'MOOMOO_MCP_TOKEN', 'TELEGRAM_BOT_TOKEN', 'MOOMOO_MCP_URL'].map(k => process.env[k]).filter(Boolean);
const ids = await load('ids.json', null);
if (!ids) throw new Error('Missing local desk resource configuration (ids.json).');
const limits = await load('config/risk_limits.json', {});
const config = { origin: 'https://api.qoder.com', siteId: '01a1f2f2-fc0e-7efc-8275-510d09472f3f',
  risk: { dailyLossHaltPct: limits.daily_loss_halt_pct ?? null, drawdownReducePct: limits.drawdown_reduce_pct ?? null, drawdownKillPct: limits.drawdown_kill_pct ?? null, maxPositionPct: limits.max_position_pct ?? null },
  agents: Object.entries(ids).filter(([k]) => k.startsWith('agent:')).map(([k, id]) => ({ id, name: k.slice(6) })),
  deployments: Object.entries(ids).filter(([k]) => k.startsWith('deployment:')).map(([k, id]) => ({ id, name: k.slice(11) })), memoryStore: ids.memory_store };
if (![...config.agents, ...config.deployments].every(r => /^[A-Za-z0-9_-]+$/.test(r.id))) throw new Error('Invalid desk resource ID.');
let seed = await load('functions/desk-seed.json', null);
if (!seed) {
  const sessions = [];
  for (const filename of await readdir(join(root, 'data/sessions')).catch(() => [])) {
    if (!filename.endsWith('.json')) continue;
    const d = await load(`data/sessions/${filename}`, null);
    if (d?.session && config.agents.some(a => a.id === d.session.agent?.id)) sessions.push(summarizeSession(d.session, d.events || [], secrets));
  }
  const decisions = [];
  const jdir = join(root, 'data/desk/journal');
  for (const day of await readdir(jdir).catch(() => [])) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) continue;
    const content = await readFile(join(jdir, day, 'decisions.jsonl'), 'utf8').catch(() => '');
    for (const line of content.split('\n').filter(Boolean)) {
      try { const d = JSON.parse(line); decisions.push({ ts: d.ts, agent: clean(d.agent, secrets), symbol: clean(d.symbol, secrets), type: clean(d.type, secrets), text: clean(d.text || JSON.stringify(d.data || {}), secrets), source: 'journal' }); } catch { /* malformed row */ }
    }
  }
  const schedules = await load('data/deployments.json', []);
  seed = { sessions, decisions, equity: [], dashboard: assemble({ sessions, agents: config.agents, schedules, decisions, stale: true,
    warnings: ['Saved local mirror. Waiting for a successful QCA refresh.'] }) };
}
const client = createCloudAgentsClient({ origin: config.origin, getToken: () => process.env.QODER_PAT, maxResponseBytes: 4 * 1024 * 1024 });
const service = createDeskService({ request: client.request, config, seed, secrets });
await writeFile(join(root, 'functions/desk-config.json'), JSON.stringify(config));
async function build() {
  const dashboard = process.argv.includes('--offline') ? seed.dashboard : await service.get();
  if (!process.argv.includes('--offline') && dashboard.stale) throw new Error('QCA refresh is incomplete. Review the local dashboard before publishing.');
  await writeFile(join(root, 'functions/desk-seed.json'), JSON.stringify(service.seed()));
  await writeFile(join(root, 'web/snapshot.json'), JSON.stringify({ ...dashboard, stale: true }));
  await mkdir(join(root, 'dist'), { recursive: true });
  for (const filename of [...staticFiles, 'snapshot.json']) {
    await mkdir(dirname(join(root, 'dist', filename)), { recursive: true });
    await copyFile(join(root, 'web', filename), join(root, 'dist', filename));
  }
  console.log(JSON.stringify({ built: true, account: dashboard.account.id, equity: dashboard.account.equity,
    brokerAsOf: dashboard.account.asOf, qcaCheckedAt: dashboard.fetchedAt, runs: dashboard.runs.length, orders: dashboard.orders.items.length, warnings: dashboard.warnings }));
}
if (process.argv.includes('--build')) { await build(); }
else {
  const p = process.argv.indexOf('--port'); const port = p >= 0 ? Number(process.argv[p + 1]) : 8766;
  if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error('Invalid port');
  const handler = createHandler(service, config, { local: true });
  const assets = new Map([['/', 'index.html'], ...staticFiles.map(filename => [`/${filename}`, filename])]);
  const types = { html: 'text/html; charset=utf-8', css: 'text/css; charset=utf-8', js: 'text/javascript; charset=utf-8', png: 'image/png', svg: 'image/svg+xml' };
  const server = createServer(async (req, res) => {
    const host = req.headers.host;
    // Loopback plus Host/Origin checks resist DNS rebinding and cross-site reads.
    if (![ `127.0.0.1:${port}`, `localhost:${port}` ].includes(host) || req.headers.origin && ![`http://127.0.0.1:${port}`, `http://localhost:${port}`].includes(req.headers.origin)) { res.writeHead(403); res.end('Forbidden'); return; }
    res.setHeader('Cache-Control', 'no-store'); res.setHeader('X-Content-Type-Options', 'nosniff');
    if (req.method !== 'GET') { res.writeHead(405); res.end('Read-only dashboard'); return; }
    const url = new URL(req.url, `http://${host}`);
    try {
      if (url.pathname === '/functions/v1/app') {
        const result = await handler(new Request(url));
        res.writeHead(result.status, Object.fromEntries(result.headers)); res.end(await result.text());
      } else if (url.pathname === '/snapshot.json') {
        res.setHeader('Content-Type', 'application/json'); res.end(JSON.stringify({ ...seed.dashboard, stale: true }));
      } else if (assets.has(url.pathname)) {
        const filename = assets.get(url.pathname);
        res.setHeader('Content-Type', types[filename.split('.').at(-1)]);
        res.end(await readFile(join(root, 'web', filename)));
      } else { res.writeHead(404); res.end('Not found'); }
    } catch { res.writeHead(503, { 'Content-Type': 'application/json' }); res.end(JSON.stringify({ ok: false, error: 'dashboard_unavailable' })); }
  });
  server.listen(port, '127.0.0.1', () => {
    const url = `http://127.0.0.1:${port}`;
    console.log(`Dashboard running at ${url} (PID ${process.pid}); read-only PAPER 5829751`);
    if (process.argv.includes('--open')) {
      const command = process.platform === 'darwin' ? 'open' : process.platform === 'win32' ? 'explorer.exe' : 'xdg-open';
      const child = spawn(command, [url], { stdio: 'ignore' });
      child.on('error', () => console.error(`Open ${url} in your browser.`));
    }
  });
  server.on('error', error => { console.error(error.code === 'EADDRINUSE' ? 'Port is in use; choose --port with a free port.' : 'Local server failed.'); process.exitCode = 1; });
}

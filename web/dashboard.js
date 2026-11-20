(() => {
  'use strict';

  const API_URL = '/functions/v1/app?action=dashboard';
  const REFRESH_MS = 60_000;
  const SNAPSHOT_GRACE_MS = 1800;
  const PAGE_SIZE = 40;
  const CLAMP_CHARS = 320;
  const START_EQUITY = 100000;
  const SVG_NS = 'http://www.w3.org/2000/svg';
  const IS_FILE = location.protocol === 'file:';
  const IS_HTTP = ['http:', 'https:'].includes(location.protocol);
  const IS_LOCAL = /^(localhost|127(?:\.\d+){3}|\[?::1\]?)$/i.test(location.hostname)
    || location.hostname.endsWith('.localhost');
  const $ = (id) => document.getElementById(id);
  const state = {
    data: null, source: null, error: null, busy: false, lastAttempt: 0,
    selectedRunId: null, selectedRun: null, runPicked: false, revealRun: false, detailFresh: false,
    decisionLimit: PAGE_SIZE, decisionType: '', expanded: new Set(),
    runLimit: PAGE_SIZE, logLimit: PAGE_SIZE, view: 'overview',
    apiData: null, newOrders: new Set(), chartKey: '', refreshTimer: 0
  };
  const views = {
    overview: ['Portfolio overview', 'Your paper portfolio. Every observation, in perspective.'],
    orders: ['Order records', 'Execution evidence from recorded broker responses.'],
    agents: ['Agent desk', 'The specialists behind the paper trading workflow.'],
    decisions: ['Decision feed', 'Recorded reasoning, journal entries and agent summaries.'],
    runs: ['Run logs', 'Inspect QCA runs, summaries and returned log entries.'],
    schedules: ['Schedules', 'Deployment cadence and reported upcoming runs.']
  };
  const viewOrder = Object.keys(views);
  // Display name, plain-language role and a 24px stroke icon for each known desk agent.
  const agentMeta = {
    'desk-lead': ['Desk Lead', 'Coordinates research, decisions and delegated reviews.', 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm3.5 5.5-2 5-5 2 2-5 5-2Z'],
    'catalyst-scout': ['Catalyst Scout', 'Researches company events and potential catalysts.', 'M13 3 5 13h6l-1 8 8-10h-6l1-8Z'],
    'momentum-scout': ['Momentum Scout', 'Evaluates momentum and technical setups.', 'm3 17 6-6 4 4 8-8m-6 0h6v6'],
    'options-scout': ['Options Scout', 'Researches options setups and contract constraints.', 'm12 3 9 5-9 5-9-5 9-5ZM3 13l9 5 9-5'],
    trader: ['Trader', 'Checks risk and handles paper execution and positions.', 'M7 4v14m0 0-3-3m3 3 3-3m7 5V6m0 0-3 3m3-3 3 3'],
    reviewer: ['Reviewer', 'Reviews outcomes, evidence and trading discipline.', 'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16Zm-3.5 8.5L11 15l4.5-5']
  };
  const agentSlugs = Object.keys(agentMeta);
  const decisionTones = {
    veto: 'negative', error: 'negative', skip: 'neutral', hold: 'warning', human_intervention: 'warning',
    idea: 'info', plan: 'info', order: 'positive', fill: 'positive',
    review: 'note', summary: 'note', regime: 'note', preflight: 'note'
  };
  const logTones = { error: 'negative', message: 'info', delegation: 'note' };
  const NY = 'America/New_York';
  const currencyFormat = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const numberFormat = new Intl.NumberFormat('en-US', { maximumFractionDigits: 4 });
  const shortNumber = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 });
  const wholeMoney = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });
  const fullFormat = new Intl.DateTimeFormat('en-US', { timeZone: NY, year: 'numeric', month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZoneName: 'short' });
  const shortFormat = new Intl.DateTimeFormat('en-US', { timeZone: NY, month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZoneName: 'short' });
  const timeFormat = new Intl.DateTimeFormat('en-US', { timeZone: NY, hour: '2-digit', minute: '2-digit', hourCycle: 'h23', timeZoneName: 'short' });
  const dayFormat = new Intl.DateTimeFormat('en-US', { timeZone: NY, weekday: 'long', month: 'short', day: 'numeric' });
  const yearFormat = new Intl.DateTimeFormat('en-US', { timeZone: NY, year: 'numeric' });
  const sessionDayFormat = new Intl.DateTimeFormat('en-US', { timeZone: NY, month: 'short', day: 'numeric' });
  const axisFormat = new Intl.DateTimeFormat('en-US', { timeZone: NY, month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
  const narrowRuns = matchMedia('(max-width: 1050px)');

  function node(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }
  function svgNode(tag, attrs = {}, text) {
    const el = document.createElementNS(SVG_NS, tag);
    Object.entries(attrs).forEach(([key, value]) => el.setAttribute(key, String(value)));
    if (text !== undefined) el.textContent = text;
    return el;
  }
  function setText(id, text) { $(id).textContent = text; }
  function sleep(ms) { return new Promise((resolve) => setTimeout(resolve, ms)); }
  function motionOK() {
    return !reducedMotion.matches && parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--site-motion') || '1') !== 0;
  }
  // Restart a one-shot CSS animation, then drop the class so re-rendered children do not replay it.
  function replay(el, className, ms = 900) {
    if (!el || !motionOK()) return;
    el.classList.remove(className);
    void el.offsetWidth;
    el.classList.add(className);
    el._replay = el._replay || {};
    clearTimeout(el._replay[className]);
    el._replay[className] = setTimeout(() => el.classList.remove(className), ms);
  }
  function money(value, unavailable = 'Unavailable') { return value === null ? unavailable : currencyFormat.format(value); }
  function number(value) { return value === null ? 'Unavailable' : numberFormat.format(value); }
  function signedMoney(value, unavailable = 'Unavailable') { return value === null ? unavailable : `${value > 0 ? '+' : ''}${currencyFormat.format(value)}`; }
  function percentage(value, unavailable = 'Unavailable') { return value === null ? unavailable : `${value > 0 ? '+' : ''}${value.toFixed(2)}%`; }
  function tone(value) { return value === null ? 'unknown' : value > 0 ? 'positive' : value < 0 ? 'negative' : ''; }
  function financial(id, value, formatter, empty = 'Unavailable', useTone = false, animate = false) {
    const el = $(id);
    const previous = el._value;
    el._value = value;
    const final = formatter(value, empty);
    el.classList.remove('positive', 'negative', 'unknown');
    const nextTone = useTone ? tone(value) : value === null ? 'unknown' : '';
    if (nextTone) el.classList.add(nextTone);
    el.setAttribute('aria-label', value === null ? 'Unavailable' : final);
    cancelAnimationFrame(el._frame);
    clearTimeout(el._settle);
    if (animate && typeof previous === 'number' && typeof value === 'number' && previous !== value && motionOK() && !document.hidden) {
      const started = performance.now(), duration = 700;
      const step = (now) => {
        const t = Math.min(1, (now - started) / duration);
        el.textContent = t < 1 ? formatter(previous + (value - previous) * (1 - (1 - t) ** 3), empty) : final;
        if (t < 1) el._frame = requestAnimationFrame(step);
      };
      el._frame = requestAnimationFrame(step);
      el._settle = setTimeout(() => { cancelAnimationFrame(el._frame); el.textContent = final; }, duration + 200);
      replay(el.closest('.metric') || el, value > previous ? 'flash-up' : 'flash-down', 1300);
    } else {
      el.textContent = final;
      if (animate && previous === undefined && value !== null) replay(el, 'value-in');
    }
  }
  function date(value) {
    if (value === null) return 'Timestamp unavailable';
    const when = new Date(value);
    return (yearFormat.format(when) === yearFormat.format(new Date()) ? shortFormat : fullFormat).format(when);
  }
  function age(value) {
    if (value === null) return 'age unknown';
    const diff = Date.now() - Date.parse(value);
    if (diff < -60_000) return 'timestamp ahead of this device';
    const minutes = Math.max(0, Math.floor(diff / 60_000));
    if (minutes < 1) return 'less than 1m ago';
    if (minutes < 60) return `${minutes}m ago`;
    if (minutes < 1440) return `${Math.floor(minutes / 60)}h ${minutes % 60}m ago`;
    return `${Math.floor(minutes / 1440)}d ${Math.floor((minutes % 1440) / 60)}h ago`;
  }
  function until(value) {
    const minutes = Math.max(0, Math.round((Date.parse(value) - Date.now()) / 60_000));
    if (minutes < 1) return 'any moment';
    if (minutes < 60) return `in ${minutes}m`;
    if (minutes < 1440) return `in ${Math.floor(minutes / 60)}h ${minutes % 60}m`;
    return `in ${Math.floor(minutes / 1440)}d ${Math.floor((minutes % 1440) / 60)}h`;
  }
  function timestamp(value, withAge = false, format = date) {
    if (value === null) return node('span', 'muted', 'Timestamp unavailable');
    const el = node('time', '', `${format(value)}${withAge ? ` · ${age(value)}` : ''}`);
    el.dateTime = value;
    el.title = `${fullFormat.format(new Date(value))} · New York`;
    return el;
  }
  function statusBadge(value) {
    const status = value.toLowerCase();
    const style = /^(completed|complete|success|succeeded|active|enabled|filled|running)$/.test(status) ? 'positive'
      : /^(error|failed|failure|rejected|denied)$/.test(status) ? 'negative'
        : /^(pending|queued|paused|partial|cancelled|canceled|waiting)$/.test(status) ? 'warning' : 'neutral';
    return node('span', `badge status ${style}${status === 'running' ? ' live' : ''}`, value || 'Unknown status');
  }
  function emptyRow(target, columns, message) {
    const row = node('tr');
    const cell = node('td', 'empty-state', message);
    cell.colSpan = columns;
    row.append(cell);
    target.replaceChildren(row);
  }
  function cell(row, text, className = '') {
    const td = node('td', className, text);
    row.append(td);
    return td;
  }
  function instrumentCell(row, item) {
    const td = cell(row);
    td.append(node('span', 'cell-primary', item.symbol || 'Symbol unavailable'));
    if (item.name) td.append(node('span', 'cell-secondary', item.name));
    return td;
  }
  function contains(query, ...values) { return !query || values.some((value) => String(value ?? '').toLocaleLowerCase().includes(query)); }
  function query(id) { return $(id).value.trim().toLocaleLowerCase(); }
  function sorted(items, key) { return [...items].sort((a, b) => Date.parse(b[key]) - Date.parse(a[key])); }
  function agentName(value) {
    return state.data?.agents.find((agent) => agent.id === value)?.name || value || 'Agent unavailable';
  }
  function agentSlug(value) { return agentName(value).trim().toLowerCase().replace(/[\s_.]+/g, '-'); }
  function agentLabel(value) {
    if (!value) return 'Agent unavailable';
    return agentMeta[agentSlug(value)]?.[0]
      || agentName(value).split(/[\s._-]+/).filter(Boolean).map((part) => part[0].toUpperCase() + part.slice(1)).join(' ');
  }
  function initials(name) { return name.split(/[\s._-]+/).filter(Boolean).slice(0, 2).map((part) => part[0]).join('').toUpperCase(); }
  function agentAvatar(value, className = 'agent-avatar') {
    const slug = agentSlug(value);
    const known = agentSlugs.indexOf(slug);
    const hue = known >= 0 ? known : [...slug].reduce((sum, char) => sum + char.charCodeAt(0), 0) % 6;
    const avatar = node('span', `${className} agent-tone-${hue}`);
    avatar.setAttribute('aria-hidden', 'true');
    if (known >= 0) {
      const icon = svgNode('svg', { viewBox: '0 0 24 24' });
      icon.append(svgNode('path', { d: agentMeta[slug][2] }));
      avatar.append(icon);
    } else avatar.textContent = initials(agentLabel(value));
    return avatar;
  }
  function agentChip(value) {
    const chip = node('span', 'agent-chip');
    chip.append(agentAvatar(value, 'agent-avatar small'), node('span', '', agentLabel(value)));
    return chip;
  }
  function decisionKey(decision) { return `${decision.ts}|${decision.agent}|${decision.type}|${decision.symbol}`; }
  function typeLabel(type) { return (type || 'decision').replace(/_/g, ' '); }

  // Accept only the documented payload. Missing/null financial values are never coerced to zero.
  function validDashboard(data) {
    const object = (value) => value !== null && typeof value === 'object' && !Array.isArray(value);
    const text = (value) => typeof value === 'string';
    const numeric = (value) => value === null || (typeof value === 'number' && Number.isFinite(value));
    const iso = (value) => text(value) && /^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/i.test(value) && Number.isFinite(Date.parse(value));
    const nullableDate = (value) => value === null || iso(value);
    const strings = (value) => Array.isArray(value) && value.every(text);
    const fields = (value, names, test) => names.every((name) => test(value[name]));
    const array = (value, test) => Array.isArray(value) && value.every((item) => object(item) && test(item));
    if (!object(data) || data.ok !== true || !nullableDate(data.fetchedAt) || typeof data.stale !== 'boolean' || !strings(data.warnings)) return false;
    const account = data.account;
    if (!object(account) || account.id !== '5829751' || account.currency !== 'USD' || !text(account.title)
      || !nullableDate(account.asOf) || !fields(account, ['equity', 'cash', 'marketValue', 'pnl', 'returnPct', 'unrealizedPnl', 'realizedPnl', 'dayPnl'], numeric)) return false;
    if (!object(data.positions) || !nullableDate(data.positions.asOf)
      || !array(data.positions.items, (p) => fields(p, ['symbol', 'name'], text) && fields(p, ['qty', 'price', 'cost', 'marketValue', 'pnl', 'pnlPct'], numeric))) return false;
    if (!object(data.orders) || !nullableDate(data.orders.asOf) || typeof data.orders.partial !== 'boolean'
      || !array(data.orders.items, (o) => fields(o, ['id', 'symbol', 'name', 'side', 'status', 'statusCode', 'note'], text)
        && fields(o, ['qty', 'filledQty', 'price', 'avgFillPrice'], numeric) && nullableDate(o.createdAt) && nullableDate(o.updatedAt))) return false;
    if (!array(data.equityHistory, (p) => iso(p.ts) && p.equity !== null && numeric(p.equity))) return false;
    if (!array(data.agents, (a) => fields(a, ['id', 'name', 'role', 'status'], text)
      && (a.version === null || text(a.version) || (typeof a.version === 'number' && Number.isFinite(a.version)))
      && nullableDate(a.lastRunAt) && fields(a, ['credits', 'runCount'], numeric))) return false;
    if (!array(data.runs, (r) => fields(r, ['id', 'agent', 'title', 'status', 'summary'], text)
      && iso(r.start) && iso(r.updatedAt) && fields(r, ['credits', 'toolCalls'], numeric) && strings(r.errors)
      && array(r.logs, (log) => iso(log.ts) && fields(log, ['type', 'agent', 'text'], text)))) return false;
    if (!array(data.decisions, (d) => iso(d.ts) && fields(d, ['agent', 'symbol', 'type', 'text'], text)
      && ['journal', 'agent summary'].includes(d.source))) return false;
    if (!array(data.schedules, (s) => fields(s, ['name', 'agent', 'status', 'cron', 'timezone'], text)
      && Array.isArray(s.upcoming) && s.upcoming.every(iso))) return false;
    // Stable IDs are necessary to preserve the selected run across responses.
    return [data.runs, data.agents].every((items) => items.every((item) => item.id.length > 0)
      && new Set(items.map((item) => item.id)).size === items.length);
  }

  class DashboardError extends Error {
    constructor(code) { super('Dashboard data unavailable'); this.code = code; }
  }
  async function requestJSON(url, timeout = 20_000) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);
    try {
      const response = await fetch(url, { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' }, signal: controller.signal });
      if (!response.ok) throw new DashboardError(response.status);
      const type = (response.headers.get('content-type') || '').split(';')[0].trim().toLowerCase();
      if (response.redirected || !/^application\/(?:[a-z0-9.+-]+\+)?json$/.test(type)) throw new DashboardError('format');
      const data = await response.json().catch(() => { throw new DashboardError('format'); });
      if (!validDashboard(data)) throw new DashboardError('format');
      return data;
    } catch (error) {
      if (error instanceof DashboardError) throw error;
      throw new DashboardError(error.name === 'AbortError' ? 'timeout' : 'network');
    } finally { clearTimeout(timer); }
  }
  function staleData() {
    return Boolean(state.data && (state.error || state.data.stale || (state.source === 'api' && Date.now() - Date.parse(state.data.fetchedAt) > 3 * REFRESH_MS)));
  }
  function renderFreshness() {
    const data = state.data;
    setText('broker-time', data ? `${date(data.account.asOf)} · ${age(data.account.asOf)}` : 'Timestamp unavailable');
    setText('fetch-time', data ? `${date(data.fetchedAt)} · ${age(data.fetchedAt)}` : 'Not fetched yet');
    const stale = staleData();
    // While the first API request is still in flight the snapshot is a placeholder, not a warning.
    const updating = state.source === 'snapshot' && state.busy && IS_HTTP && !state.error;
    const connection = $('connection-state');
    connection.className = `badge ${updating ? 'neutral' : stale ? 'warning' : state.source === 'api' ? 'info' : 'neutral'}`;
    connection.textContent = data ? updating ? 'Snapshot · updating' : `${state.source === 'snapshot' ? 'Snapshot' : 'API data'}${stale ? ' · stale' : ''}` : state.busy ? 'Connecting' : 'Unavailable';
    $('sign-in').hidden = !(state.error === 401 && IS_HTTP && !IS_LOCAL);
    $('snapshot-import').hidden = !IS_FILE;
    const warnings = data?.warnings || [];
    $('warning-list').replaceChildren(...warnings.map((warning) => node('li', '', warning)));
    $('warning-list').hidden = warnings.length === 0;
    setText('coverage-summary', warnings.length ? `${warnings.length} ${warnings.length === 1 ? 'note' : 'notes'}` : 'Recorded data');
    let title = '';
    let message = '';
    const retained = data ? ` The ${state.source === 'snapshot' ? 'snapshot' : 'previous response'} remains visible and is stale; it is not a current API result.` : ' No verified dashboard data is available.';
    if (state.error === 401) {
      title = 'Sign-in required';
      message = `${IS_LOCAL ? 'The local API requires authentication. Use the configured local server; hosted sign-in is not available on localhost.' : 'Authenticate with Qoder to access this private desk.'}${retained}`;
    } else if (state.error === 403) {
      title = 'Access denied';
      message = `This account does not have access to the dashboard. Contact the site owner.${retained}`;
    } else if (state.error === 503) {
      title = 'Dashboard service unavailable';
      message = `The backend cannot currently refresh the desk. Try Refresh data again later.${retained}`;
    } else if (state.error) {
      title = state.error === 'format' ? 'Dashboard response could not be verified' : 'Dashboard refresh failed';
      message = `${state.error === 'format' ? 'The server did not return the expected JSON contract. Login pages and raw server errors are not displayed.' : state.error === 'timeout' ? 'The request timed out. Check the service and try again.' : 'The dashboard API could not be reached. Check the connection or local API server.'}${retained}`;
    } else if (IS_FILE) {
      title = data ? 'Local snapshot preview' : 'Local file preview · awaiting real data';
      message = 'File previews cannot call the same-origin API, and browsers may block automatic snapshot reads. Open the supplied snapshot.json below, or use the local HTTP server. No sample account values are used.';
    } else if (state.source === 'snapshot' && !updating) {
      title = 'Snapshot preview · not API-refreshed';
      message = 'Showing the exported real-data snapshot. It remains labeled as a snapshot until a dashboard API request succeeds.';
    } else if (stale && !updating) {
      title = 'Dashboard data is stale';
      message = data.stale ? 'The API marked this response as stale. Broker timestamps remain the time of the recorded account observations.' : 'The QCA fetch timestamp is more than three minutes old. A successful request does not make recorded broker values current.';
    } else if (!data && !state.busy) {
      title = 'Waiting for dashboard data';
      message = 'No real snapshot or API response has loaded. Account values remain unavailable.';
    }
    $('notice').hidden = !title;
    setText('notice-title', title);
    setText('notice-text', message);
    setText('refresh-policy', IS_FILE ? 'File preview · API refresh requires HTTP · Times in New York' : document.hidden ? 'Auto-refresh paused while hidden · Times in New York' : 'Refresh every 60s while visible · Times in New York');
  }
  function renderAccount() {
    const a = state.data.account;
    financial('metric-equity', a.equity, money, '—', false, true);
    financial('metric-return', a.returnPct, percentage, '—', true, true);
    financial('metric-cash', a.cash, money, '—', false, true);
    setText('metric-pnl', a.pnl === null ? 'Total P&L unavailable' : `${signedMoney(a.pnl)} total P&L`);
    // The account query may omit unrealized P&L; show the recorded positions figure under its own label instead of a blank card.
    const positionsPnl = typeof state.data.positions.pnl === 'number' ? state.data.positions.pnl : null;
    const useAccount = a.unrealizedPnl !== null || positionsPnl === null;
    setText('metric-unrealized-label', useAccount ? 'Unrealized P&L' : 'Positions P&L');
    financial('metric-unrealized', useAccount ? a.unrealizedPnl : positionsPnl, signedMoney, '—', true, true);
    setText('metric-unrealized-note', a.unrealizedPnl !== null ? 'Account-wide broker figure'
      : positionsPnl !== null ? 'Recorded positions only · not account-wide' : 'Not returned by the account query');
    const delta = $('metric-equity-delta');
    delta.hidden = a.pnl === null;
    if (a.pnl !== null) {
      delta.className = `delta-chip ${tone(a.pnl) || 'flat'}`;
      delta.textContent = `${a.pnl > 0 ? '▲' : a.pnl < 0 ? '▼' : '■'} ${money(Math.abs(a.pnl))}${a.returnPct === null ? '' : ` · ${percentage(a.returnPct)}`}`;
    }
    financial('detail-market-value', a.marketValue, money);
    financial('detail-cash', a.cash, money);
    financial('detail-realized', a.realizedPnl, signedMoney, 'Unavailable', true);
    financial('detail-day', a.dayPnl, signedMoney, 'Unavailable', true);
    setText('account-title', a.title || 'Account title unavailable');
    setText('account-id', `${a.id} · PAPER · ${a.currency}`);
    const challenge = $('challenge-name');
    challenge.textContent = a.title || '';
    challenge.hidden = !a.title;
    const risk = state.data.risk;
    const valid = (value) => typeof value === 'number' && Number.isFinite(value);
    const limit = (value) => valid(value) ? `${shortNumber.format(value)}%` : 'Unavailable';
    setText('risk-drawdown', limit(risk?.observedDrawdownPct));
    setText('risk-daily', limit(risk?.dailyLossHaltPct));
    setText('risk-limits', `${limit(risk?.drawdownReducePct)} / ${limit(risk?.drawdownKillPct)}`);
    setText('risk-position', limit(risk?.maxPositionPct));
    const meter = $('risk-meter');
    const usable = risk && valid(risk.observedDrawdownPct) && valid(risk.drawdownReducePct) && valid(risk.drawdownKillPct) && risk.drawdownKillPct > 0;
    meter.hidden = !usable;
    if (usable) {
      const share = Math.min(1, Math.max(0, risk.observedDrawdownPct / risk.drawdownKillPct));
      const level = risk.observedDrawdownPct >= risk.drawdownKillPct ? 'negative' : risk.observedDrawdownPct >= risk.drawdownReducePct ? 'warning' : 'positive';
      $('risk-meter-fill').style.transform = `scaleX(${Math.max(share, .004)})`;
      $('risk-meter-fill').className = `risk-meter-fill ${level}`;
      $('risk-meter-mark').style.left = `${Math.min(100, risk.drawdownReducePct / risk.drawdownKillPct * 100)}%`;
      setText('risk-meter-reduce', `Reduce ${limit(risk.drawdownReducePct)}`);
      setText('risk-meter-stop', `Stop ${limit(risk.drawdownKillPct)}`);
      setText('risk-meter-text', `Observed drawdown ${limit(risk.observedDrawdownPct)} of the ${limit(risk.drawdownKillPct)} stop level.`);
    }
  }
  function niceStep(raw) {
    const power = 10 ** Math.floor(Math.log10(raw));
    const scaled = raw / power;
    return (scaled <= 1 ? 1 : scaled <= 2 ? 2 : scaled <= 2.5 ? 2.5 : scaled <= 5 ? 5 : 10) * power;
  }
  // Narrow screens get a narrower drawing so axis text is not scaled down to illegibility.
  function chartIsNarrow() {
    const available = $('equity-chart').clientWidth;
    return available ? available < 560 : Boolean(state.chartNarrow);
  }
  function renderChart() {
    const points = [...state.data.equityHistory].sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts));
    const container = $('equity-chart');
    const rows = $('equity-rows');
    $('equity-records').hidden = points.length === 0;
    if (!points.length) {
      rows.replaceChildren();
      state.chartKey = '';
      container.replaceChildren(node('p', 'empty-state', 'No recorded equity history is available.'));
      return;
    }
    rows.replaceChildren(...points.map((point) => {
      const row = node('tr');
      cell(row).append(timestamp(point.ts));
      cell(row, money(point.equity), 'numeric');
      return row;
    }));
    const narrow = chartIsNarrow();
    state.chartNarrow = narrow;
    const width = narrow ? 480 : 760, height = narrow ? 270 : 290, left = narrow ? 64 : 74, right = 18, top = 18, bottom = 44;
    const plotWidth = width - left - right, plotHeight = height - top - bottom;
    let min = START_EQUITY, max = START_EQUITY;
    points.forEach((point) => { min = Math.min(min, point.equity); max = Math.max(max, point.equity); });
    const step = niceStep(Math.max(max - min, 40) / 4);
    const low = Math.floor((min - step * .25) / step) * step;
    const high = Math.ceil((max + step * .25) / step) * step;
    // Compress only long closures (overnight, weekends) so sessions are not joined by a long flat line.
    const times = points.map((point) => Date.parse(point.ts));
    const gaps = times.slice(1).map((time, index) => time - times[index]);
    const ordered = [...gaps].sort((a, b) => a - b);
    const closure = Math.max((ordered[Math.floor(ordered.length / 2)] || 0) * 4, 30 * 60_000);
    const offsets = [0];
    const breaks = [];
    gaps.forEach((gap, index) => {
      const closed = gap > 3 * 3_600_000 && gap > closure;
      offsets.push(offsets[index] + (closed ? closure : gap));
      if (closed) breaks.push(index + 1);
    });
    const total = offsets[offsets.length - 1] || 1;
    const xs = points.map((_, index) => points.length === 1 ? left + plotWidth / 2 : left + offsets[index] / total * plotWidth);
    const y = (equity) => top + (1 - (equity - low) / (high - low)) * plotHeight;
    const ys = points.map((point) => y(point.equity));
    const last = points.length - 1;
    const chart = svgNode('svg', { viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-labelledby': 'chart-title chart-description' });
    chart.append(svgNode('title', { id: 'chart-title' }, 'Recorded paper-account equity'));
    chart.append(svgNode('desc', { id: 'chart-description' }, `${points.length} observed values, from ${date(points[0].ts)} to ${date(points[last].ts)}. Latest observed equity ${money(points[last].equity)}. Dashed benchmark is the $100,000 paper start. Lines connect observations only, not continuous live prices. Closed-market gaps are compressed. Exact values are in the observation table.`));
    const gradient = svgNode('linearGradient', { id: 'equity-fill', x1: 0, x2: 0, y1: 0, y2: 1 });
    gradient.append(svgNode('stop', { offset: '0%', class: 'chart-fill-top' }), svgNode('stop', { offset: '100%', class: 'chart-fill-bottom' }));
    const defs = svgNode('defs');
    defs.append(gradient);
    chart.append(defs);
    for (let value = low; value <= high + step / 2; value += step) {
      const yy = y(value);
      chart.append(svgNode('line', { class: 'chart-grid', x1: left, x2: width - right, y1: yy, y2: yy }));
      chart.append(svgNode('text', { class: 'chart-axis', x: left - 12, y: yy + 4, 'text-anchor': 'end' }, wholeMoney.format(value)));
    }
    breaks.forEach((index) => {
      const xx = (xs[index - 1] + xs[index]) / 2;
      chart.append(svgNode('line', { class: 'chart-break', x1: xx, x2: xx, y1: top, y2: top + plotHeight }));
    });
    chart.append(svgNode('line', { class: 'chart-base', x1: left, x2: width - right, y1: y(START_EQUITY), y2: y(START_EQUITY) }));
    if (points.length > 1) {
      const floor = top + plotHeight;
      chart.append(svgNode('path', { class: 'chart-area', fill: 'url(#equity-fill)', d: `M${xs[0]},${floor} ${points.map((_, index) => `L${xs[index]},${ys[index]}`).join(' ')} L${xs[last]},${floor} Z` }));
      breaks.forEach((index) => chart.append(svgNode('line', { class: 'chart-gap', x1: xs[index - 1], y1: ys[index - 1], x2: xs[index], y2: ys[index] })));
      chart.append(svgNode('path', { class: 'chart-line', pathLength: 1, d: points.map((_, index) => `${index === 0 || breaks.includes(index) ? 'M' : 'L'}${xs[index]},${ys[index]}`).join(' ') }));
    }
    points.forEach((_, index) => chart.append(svgNode('circle', { class: `chart-dot${index === last ? ' latest' : ''}`, cx: xs[index], cy: ys[index], r: index === last ? 4.5 : 2 })));
    // Label each session start plus the latest observation, skipping labels that would collide.
    const sessionFormat = breaks.length ? sessionDayFormat : axisFormat;
    const labelWidth = breaks.length ? 46 : 92;
    const lastStart = width - right - 92;
    let occupied = -Infinity;
    [0, ...breaks].forEach((index) => {
      if (xs[index] < occupied + 12 || (points.length > 1 && xs[index] + labelWidth > lastStart - 12)) return;
      chart.append(svgNode('text', { class: 'chart-axis', x: xs[index], y: height - 14, 'text-anchor': 'start' }, sessionFormat.format(new Date(points[index].ts))));
      occupied = xs[index] + labelWidth;
    });
    chart.append(svgNode('text', { class: 'chart-axis', x: points.length > 1 ? width - right : xs[0], y: height - 14, 'text-anchor': points.length > 1 ? 'end' : 'middle' }, axisFormat.format(new Date(points[last].ts))));
    const cursor = svgNode('line', { class: 'chart-cursor', y1: top, y2: top + plotHeight, x1: 0, x2: 0 });
    const focus = svgNode('circle', { class: 'chart-focus', r: 5.5, cx: 0, cy: 0 });
    const hit = svgNode('rect', { class: 'chart-hit', x: left - 8, y: top, width: plotWidth + 16, height: plotHeight });
    chart.append(cursor, focus, hit);
    const tip = node('div', 'chart-tooltip');
    tip.hidden = true;
    const frame = node('div', 'chart-frame');
    frame.tabIndex = 0;
    frame.setAttribute('role', 'group');
    frame.setAttribute('aria-label', 'Equity chart. Use the left and right arrow keys to step through observations.');
    let active = -1;
    const show = (index) => {
      active = Math.max(0, Math.min(last, index));
      const point = points[active];
      const change = point.equity - START_EQUITY;
      cursor.setAttribute('x1', xs[active]);
      cursor.setAttribute('x2', xs[active]);
      focus.setAttribute('cx', xs[active]);
      focus.setAttribute('cy', ys[active]);
      frame.classList.add('is-inspecting');
      tip.replaceChildren(node('strong', '', money(point.equity)), node('span', tone(change) || 'muted', `${signedMoney(change)} vs start`), node('span', 'muted', date(point.ts)));
      tip.hidden = false;
      tip.style.left = `${xs[active] / width * 100}%`;
      tip.style.top = `${ys[active] / height * 100}%`;
      tip.classList.toggle('flip', xs[active] > width * .62);
      tip.classList.toggle('below', ys[active] < height * .34);
    };
    const hide = () => { active = -1; tip.hidden = true; frame.classList.remove('is-inspecting'); };
    const nearest = (event) => {
      const box = chart.getBoundingClientRect();
      const target = (event.clientX - box.left) / box.width * width;
      let best = 0;
      xs.forEach((value, index) => { if (Math.abs(value - target) < Math.abs(xs[best] - target)) best = index; });
      show(best);
    };
    hit.addEventListener('pointermove', nearest);
    hit.addEventListener('pointerdown', nearest);
    hit.addEventListener('pointerleave', (event) => { if (event.pointerType === 'mouse') hide(); });
    frame.addEventListener('blur', hide);
    frame.addEventListener('keydown', (event) => {
      const next = event.key === 'ArrowRight' ? (active < 0 ? last : active + 1) : event.key === 'ArrowLeft' ? (active < 0 ? last : active - 1)
        : event.key === 'Home' ? 0 : event.key === 'End' ? last : null;
      if (event.key === 'Escape') { hide(); return; }
      if (next === null) return;
      event.preventDefault();
      show(next);
    });
    frame.append(chart, tip);
    const hadFocus = container.contains(document.activeElement);
    container.replaceChildren(frame);
    if (hadFocus) frame.focus({ preventScroll: true });
    const key = `${points.length}|${points[last].ts}|${points[last].equity}`;
    if (key !== state.chartKey) replay(frame, 'chart-draw', 1600);
    state.chartKey = key;
    setText('chart-caption', `${points.length} recorded observation${points.length === 1 ? '' : 's'} · Lines connect observations only; intraperiod moves are unknown.${breaks.length ? ' Closed-market gaps are compressed.' : ''} Times in New York.`);
  }
  function renderPositions() {
    const positions = state.data.positions;
    const rows = $('positions-rows');
    const open = positions.items.filter((position) => position.qty !== 0);
    const closed = positions.items.filter((position) => position.qty === 0);
    setText('positions-time', `Observed ${date(positions.asOf)} · ${age(positions.asOf)}`);
    setText('positions-count', closed.length ? `${open.length} open · ${closed.length} closed` : `${positions.items.length} reported`);
    setText('positions-scope-note', `P&L for these recorded positions: ${typeof positions.pnl === 'number' ? signedMoney(positions.pnl) : 'Unavailable'}. ${positions.market == null ? '' : `Query market: ${positions.market}. `}This is not an account-wide unrealized P&L figure; position and account timestamps may differ.`);
    if (!positions.items.length) {
      emptyRow(rows, 7, positions.asOf === null ? 'Position data is unavailable; an empty portfolio is not confirmed.' : 'No positions in this recorded response.');
      return;
    }
    const line = (position, isClosed) => {
      const row = node('tr', isClosed ? 'is-closed' : '');
      instrumentCell(row, position);
      cell(row, number(position.qty), 'numeric');
      cell(row, money(position.cost), 'numeric');
      cell(row, money(position.price), 'numeric');
      cell(row, money(position.marketValue), 'numeric');
      cell(row, signedMoney(position.pnl), `numeric ${tone(position.pnl)}`);
      cell(row, percentage(position.pnlPct), `numeric ${tone(position.pnlPct)}`);
      return row;
    };
    const output = open.map((position) => line(position, false));
    if (!open.length) {
      const none = node('tr');
      const noneCell = cell(none, 'No open positions in this recorded response.', 'empty-state compact');
      noneCell.colSpan = 7;
      output.push(none);
    }
    if (closed.length) {
      const group = node('tr', 'group-row');
      const groupCell = cell(group, `Closed · quantity 0 in this broker response (${closed.length})`);
      groupCell.colSpan = 7;
      output.push(group, ...closed.map((position) => line(position, true)));
    }
    rows.replaceChildren(...output);
  }
  function options(id, values, label = (value) => value) {
    const select = $(id), selected = select.value;
    const unique = [...new Set(values.filter(Boolean))].sort((a, b) => label(a).localeCompare(label(b)));
    const first = select.options[0].cloneNode(true);
    select.replaceChildren(first);
    unique.forEach((value) => {
      const option = node('option', '', label(value));
      option.value = value;
      select.append(option);
    });
    if (selected && !unique.includes(selected)) {
      const retained = node('option', '', `${label(selected)} (not in latest response)`);
      retained.value = selected;
      select.append(retained);
    }
    select.value = selected;
  }
  function syncFilters() {
    const data = state.data;
    options('order-status', data.orders.items.map((o) => o.status));
    options('decision-agent', data.decisions.map((d) => agentName(d.agent)), agentLabel);
    options('run-agent', data.runs.flatMap((r) => [agentName(r.agent), ...r.logs.map((log) => agentName(log.agent))]), agentLabel);
    options('run-status', data.runs.map((r) => r.status));
  }
  function renderOrders() {
    if (!state.data) return;
    const orders = state.data.orders;
    const search = query('order-search'), status = $('order-status').value;
    const items = sorted(orders.items.filter((o) => (!status || status === o.status) && contains(search, o.symbol, o.name, o.id, o.note, o.side, o.status)), 'updatedAt');
    setText('orders-scope-badge', orders.partial ? 'Partial / sampled records' : 'Returned record set');
    $('orders-scope-badge').className = `badge ${orders.partial ? 'warning' : 'neutral'}`;
    setText('orders-scope', orders.partial ? 'Partial / sampled order records from agent logs. These rows do not establish total orders, all fills or the current open-order count.' : 'Showing the order records returned by the backend from agent logs; not a live order book. Coverage is limited to the recorded response and its timestamp.');
    setText('order-results', `${items.length} matching record${items.length === 1 ? '' : 's'}${orders.partial ? ' in sample' : ' in response'}`);
    setText('orders-time', `Latest history query: ${date(orders.asOf)} · ${age(orders.asOf)}. Each row has its own observation time; later queries may not have rechecked older orders. All monetary values in USD.`);
    if (!items.length) {
      emptyRow($('orders-rows'), 8, orders.items.length ? 'No records match these filters.' : 'No order records returned. This does not confirm the absence of open orders.');
      return;
    }
    $('orders-rows').replaceChildren(...items.map((order) => {
      const row = node('tr', state.newOrders.has(order.id) ? 'row-new' : '');
      instrumentCell(row, order).append(node('span', 'cell-secondary mono', `ID ${order.id}`));
      cell(row, order.side || 'Unavailable', `order-side ${/^buy/i.test(order.side) ? 'side-buy' : /^sell/i.test(order.side) ? 'side-sell' : ''}`);
      const badge = statusBadge(order.status);
      if (order.statusCode) badge.title = `Broker status code ${order.statusCode}`;
      cell(row).append(badge);
      cell(row, `${number(order.qty)} / ${number(order.filledQty)}`, 'numeric');
      cell(row, money(order.price), 'numeric');
      cell(row, money(order.avgFillPrice), 'numeric');
      const timeCell = cell(row);
      const updated = timestamp(order.updatedAt);
      updated.className = 'cell-date';
      timeCell.append(updated);
      const details = [];
      if (order.createdAt && order.updatedAt && Math.abs(Date.parse(order.updatedAt) - Date.parse(order.createdAt)) >= 60_000) details.push(`Created ${date(order.createdAt)}`);
      details.push(order.observedAt ? `Observed ${age(order.observedAt)}` : 'Observation time unavailable');
      const secondary = node('span', 'cell-secondary order-observation', details.join(' · '));
      if (order.observedAt) secondary.title = `Observed ${fullFormat.format(new Date(order.observedAt))} · New York`;
      timeCell.append(secondary);
      cell(row, order.note || 'No note recorded', 'order-note');
      return row;
    }));
  }
  // Hand-off map built only from recorded runs: an edge means an agent logged entries inside a run another agent led.
  function renderAgentFlow() {
    const card = $('agent-flow-card'), stage = $('agent-flow');
    const agents = state.data?.agents || [];
    const find = (value) => agents.find((agent) => value === agent.id || value === agent.name);
    const edges = new Map();
    (state.data?.runs || []).forEach((run) => {
      const lead = find(run.agent);
      if (!lead) return;
      const entries = new Map();
      run.logs.forEach((log) => {
        const member = find(log.agent);
        if (member && member !== lead) entries.set(member, (entries.get(member) || 0) + 1);
      });
      entries.forEach((count, member) => {
        const key = `${lead.id}>${member.id}`;
        const edge = edges.get(key) || { from: lead, to: member, runs: 0, entries: 0 };
        edge.runs += 1;
        edge.entries += count;
        edges.set(key, edge);
      });
    });
    const links = [...edges.values()];
    if (!agents.length || !links.length) {
      card.hidden = true;
      stage.replaceChildren();
      state.flowKey = '';
      return;
    }
    const leads = agents.filter((agent) => links.some((link) => link.from === agent));
    const members = agents.filter((agent) => !leads.includes(agent) && links.some((link) => link.to === agent));
    const solo = agents.filter((agent) => !leads.includes(agent) && !members.includes(agent));
    const columns = [['Leads the run', leads], ['Brought into those runs', members], ['Works on its own', solo]].filter(([, list]) => list.length);
    const vertical = narrowRuns.matches;
    const scheduleCount = (agent) => state.data.schedules.filter((item) => item.agent === agent.id || item.agent === agent.name).length;
    const key = JSON.stringify([vertical, columns.map(([, list]) => list.map((agent) => [agent.id, scheduleCount(agent)])), links.map((link) => [link.from.id, link.to.id, link.runs, link.entries])]);
    card.hidden = false;
    if (key === state.flowKey) return;
    state.flowKey = key;
    // Wide: three columns left to right. Narrow: leads beside a stacked list of members, solo agents in a row below.
    const spot = new Map();
    const band = Math.max(members.length, leads.length * 1.5) * 68;
    const height = vertical ? 34 + band + (solo.length ? 132 : 0) : Math.max(310, 70 + Math.max(...columns.map(([, list]) => list.length)) * 64);
    stage.style.height = `${height}px`;
    columns.forEach(([, list], column) => {
      list.forEach((agent, row) => {
        const share = (row + .5) / list.length;
        if (!vertical) spot.set(agent, [columns.length === 1 ? 50 : 15 + (column * 70) / (columns.length - 1), 16 + share * 80]);
        else if (list === solo) spot.set(agent, [share * 100, ((height - 52) / height) * 100]);
        else spot.set(agent, [list === leads ? 17 : 69, ((34 + share * band) / height) * 100]);
      });
    });
    const svg = svgNode('svg', { class: 'flow-lines', viewBox: '0 0 100 100', preserveAspectRatio: 'none', 'aria-hidden': 'true' });
    const layer = node('div', 'flow-layer');
    const parts = [];
    const most = Math.max(...links.map((link) => link.runs));
    links.forEach((link, index) => {
      const [x1, y1] = spot.get(link.from), [x2, y2] = spot.get(link.to);
      const mx = (x1 + x2) / 2, my = (y1 + y2) / 2;
      const d = vertical ? `M${x1} ${y1} C${x1} ${my} ${x2} ${my} ${x2} ${y2}` : `M${x1} ${y1} C${mx} ${y1} ${mx} ${y2} ${x2} ${y2}`;
      const line = svgNode('path', { class: 'flow-edge', d });
      line.style.strokeWidth = `${(1.5 + 2.5 * (link.runs / most)).toFixed(2)}px`;
      const pulse = svgNode('path', { class: 'flow-pulse', d });
      pulse.style.animationDelay = `${index * -0.45}s`;
      svg.append(line, pulse);
      const label = node('span', 'flow-count', `${link.runs} run${link.runs === 1 ? '' : 's'}`);
      label.style.left = `${mx}%`;
      label.style.top = `${my}%`;
      label.title = `${agentLabel(link.to.name)} logged ${number(link.entries)} entr${link.entries === 1 ? 'y' : 'ies'} in ${link.runs} run${link.runs === 1 ? '' : 's'} led by ${agentLabel(link.from.name)}`;
      if (!vertical) layer.append(label);
      parts.push({ els: [line, pulse, label], agents: [link.from, link.to] });
    });
    columns.forEach(([caption, list], column) => {
      const tag = node('span', 'flow-caption', caption);
      const [x, y] = spot.get(list[0]);
      tag.style.left = `${vertical && list === solo ? 50 : x}%`;
      tag.style.top = vertical && list === solo ? `${height - 132 + 12}px` : '0';
      layer.append(tag);
      list.forEach((agent, row) => {
        const [left, top] = spot.get(agent);
        const button = node('button', vertical && list !== members ? 'flow-node is-stacked' : 'flow-node');
        button.type = 'button';
        button.style.left = `${left}%`;
        button.style.top = `${top}%`;
        button.style.setProperty('--i', column * 2 + row);
        const schedules = scheduleCount(agent);
        const copy = node('span', 'flow-node-copy');
        const shared = links.filter((link) => link.to === agent).reduce((sum, link) => sum + link.runs, 0);
        const detail = vertical && shared ? `${shared} shared run${shared === 1 ? '' : 's'}` : schedules ? `${schedules} schedule${schedules === 1 ? '' : 's'}` : 'No schedule';
        copy.append(node('strong', '', agentLabel(agent.name)), node('small', '', detail));
        button.append(agentAvatar(agent.name), copy);
        button.title = 'Jump to this agent\u2019s card';
        const linked = new Set([agent]);
        links.forEach((link) => { if (link.from === agent) linked.add(link.to); if (link.to === agent) linked.add(link.from); });
        const focus = (on) => {
          stage.classList.toggle('has-focus', on);
          parts.forEach((part) => part.els.forEach((el) => el.classList.toggle('is-linked', on && (part.agents.length === 1 ? linked.has(part.agents[0]) : part.agents.includes(agent)))));
        };
        button.addEventListener('pointerenter', () => focus(true));
        button.addEventListener('pointerleave', () => focus(false));
        button.addEventListener('focus', () => focus(true));
        button.addEventListener('blur', () => focus(false));
        button.addEventListener('click', () => {
          const target = $(`agent-card-${agentSlug(agent.name)}`);
          if (!target) return;
          target.scrollIntoView({ behavior: motionOK() ? 'smooth' : 'auto', block: 'center' });
          replay(target, 'is-spotlit', 1600);
        });
        layer.append(button);
        parts.push({ els: [button], agents: [agent] });
      });
    });
    const summary = node('p', 'sr-only', links.map((link) => `${agentLabel(link.from.name)} brought ${agentLabel(link.to.name)} into ${link.runs} run${link.runs === 1 ? '' : 's'}.`).join(' '));
    stage.classList.toggle('is-vertical', vertical);
    stage.classList.remove('has-focus');
    stage.replaceChildren(svg, layer, summary);
    if (!document.hidden) replay(stage, 'is-arriving', 1200);
    const total = state.data.runs.length;
    setText('agent-flow-note', `Counted from the ${total} returned run${total === 1 ? '' : 's'}: agents are linked when one logged entries inside a run another led. Thicker lines mean more shared runs. Select an agent to jump to its card.`);
  }
  function renderAgents() {
    const agents = state.data?.agents;
    const grid = $('agent-grid');
    grid.replaceChildren();
    if (!agents || !agents.length) {
      agentSlugs.forEach((slug) => {
        const card = node('article', 'card agent-card');
        const top = node('div', 'agent-card-top');
        top.append(agentAvatar(slug), node('span', 'badge neutral', 'Not reported'));
        card.append(top, node('h3', '', agentMeta[slug][0]), node('p', 'agent-role', agentMeta[slug][1]), node('p', 'footnote', 'Expected role only. No roster, status or usage confirmed.'));
        grid.append(card);
      });
      setText('agent-count', 'Roster unavailable');
    } else {
      setText('agent-count', `${agents.length} reported agents`);
      const mine = (value, agent) => value === agent.id || value === agent.name;
      agents.forEach((agent) => {
        const card = node('article', 'card agent-card');
        card.id = `agent-card-${agentSlug(agent.name)}`;
        const top = node('div', 'agent-card-top');
        top.append(agentAvatar(agent.name), statusBadge(agent.status));
        const identity = node('p', 'agent-identity mono', `${agent.name}${agent.version === null || agent.version === '' ? '' : ` · v${agent.version}`}`);
        const blurb = agentMeta[agentSlug(agent.name)]?.[1];
        card.append(top, node('h3', '', agentLabel(agent.name)), identity);
        if (agent.role) card.append(node('p', 'agent-tag', agent.role));
        card.append(node('p', 'agent-role', blurb || agent.role || 'Role not reported'));
        const decisions = state.data.decisions.filter((decision) => mine(decision.agent, agent));
        const matchingRuns = state.data.runs.filter((run) => mine(run.agent, agent) || run.logs.some((log) => mine(log.agent, agent)));
        const latestDecision = sorted(decisions, 'ts')[0];
        const latestRun = sorted(matchingRuns.filter((run) => mine(run.agent, agent)), 'start')[0];
        const latest = node('div', 'agent-latest');
        if (latestDecision) {
          const head = node('div', 'agent-latest-head');
          head.append(node('span', '', 'Latest decision'), node('span', `badge ${decisionTones[latestDecision.type] || 'neutral'}`, typeLabel(latestDecision.type)));
          if (latestDecision.symbol) head.append(node('span', 'badge info', latestDecision.symbol));
          latest.append(head, node('p', '', latestDecision.text || 'No decision text recorded.'), timestamp(latestDecision.ts, true));
        } else if (latestRun) {
          const head = node('div', 'agent-latest-head');
          head.append(node('span', '', 'Latest run'));
          latest.append(head, node('p', '', latestRun.title || 'Untitled run'), timestamp(latestRun.start, true));
        } else latest.append(node('p', 'muted', 'No decisions or runs in the returned records.'));
        card.append(latest);
        const stats = node('div', 'agent-stats');
        [['Runs led', number(agent.runCount)], ['Credits', agent.credits === null ? 'Unavailable' : shortNumber.format(agent.credits)], ['Decisions', number(decisions.length)]].forEach(([label, value]) => {
          const stat = node('div');
          stat.append(node('span', '', label), node('strong', '', value));
          stats.append(stat);
        });
        card.append(stats, node('p', 'agent-last-run', `Last run ${date(agent.lastRunAt)} · ${age(agent.lastRunAt)}`));
        if (matchingRuns.length) {
          const button = node('button', 'button agent-run-button', `View ${matchingRuns.length} related run${matchingRuns.length === 1 ? '' : 's'}`);
          button.title = 'Runs this agent led or appears in';
          button.type = 'button';
          button.addEventListener('click', () => {
            $('run-agent').value = agent.name;
            $('run-status').value = '';
            $('log-search').value = '';
            selectRun(sorted(matchingRuns, 'start')[0], true);
            setView('runs', { focus: true });
          });
          card.append(button);
        }
        grid.append(card);
      });
    }
    renderAgentFlow();
    $('advisor-card').hidden = Boolean(agents?.some((agent) => /(^|[\s._-])advisor($|[\s._-])/i.test(`${agent.id} ${agent.name}`)));
  }
  function renderDecisions(mode) {
    if (!state.data) return;
    const search = query('decision-search'), agent = $('decision-agent').value, source = $('decision-source').value;
    const base = sorted(state.data.decisions.filter((d) => (!agent || agentName(d.agent) === agent) && (!source || d.source === source) && contains(search, d.symbol, d.text, d.type, agentName(d.agent))), 'ts');
    const counts = new Map();
    base.forEach((decision) => counts.set(decision.type, (counts.get(decision.type) || 0) + 1));
    if (state.decisionType && !counts.has(state.decisionType)) state.decisionType = '';
    const chips = $('decision-types');
    const focused = chips.contains(document.activeElement) ? document.activeElement.dataset.type : null;
    chips.replaceChildren(...[['', base.length], ...[...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))].map(([type, count]) => {
      const chip = node('button', `chip ${type ? `chip-${decisionTones[type] || 'neutral'}` : ''}`);
      chip.type = 'button';
      chip.dataset.type = type;
      chip.setAttribute('aria-pressed', String(state.decisionType === type));
      chip.append(node('span', '', type ? typeLabel(type) : 'All'), node('b', '', String(count)));
      chip.addEventListener('click', () => { state.decisionType = type; state.decisionLimit = PAGE_SIZE; renderDecisions('filter'); });
      return chip;
    }));
    chips.hidden = base.length === 0;
    if (focused !== null) [...chips.children].find((chip) => chip.dataset.type === focused)?.focus({ preventScroll: true });
    const items = state.decisionType ? base.filter((decision) => decision.type === state.decisionType) : base;
    const feed = $('decision-feed');
    const previousCount = feed.querySelectorAll('.decision-item').length;
    setText('decision-results', `${items.length} matching decision${items.length === 1 ? '' : 's'} · ${Math.min(items.length, state.decisionLimit)} shown`);
    $('more-decisions').hidden = items.length <= state.decisionLimit;
    if (!items.length) {
      feed.replaceChildren(node('li', 'empty-state', state.data.decisions.length ? 'No decisions match these filters.' : 'No decision records were returned.'));
      return;
    }
    const output = [];
    let day = '';
    items.slice(0, state.decisionLimit).forEach((decision, index) => {
      const label = dayFormat.format(new Date(decision.ts));
      if (label !== day) {
        day = label;
        output.push(node('li', 'decision-day', label));
      }
      const key = decisionKey(decision);
      const li = node('li', `decision-item tone-${decisionTones[decision.type] || 'neutral'}`);
      if (mode === 'more' && index >= previousCount) {
        li.classList.add('item-in');
        li.style.setProperty('--i', String(Math.min(index - previousCount, 8)));
      }
      const time = node('div', 'decision-time');
      time.append(timestamp(decision.ts, false, (value) => timeFormat.format(new Date(value))));
      const body = node('div');
      const meta = node('div', 'decision-meta');
      meta.append(agentChip(decision.agent), node('span', `badge ${decisionTones[decision.type] || 'neutral'}`, typeLabel(decision.type)));
      if (decision.symbol) meta.append(node('span', 'badge info', decision.symbol));
      if (decision.source !== 'journal') meta.append(node('span', 'badge neutral', 'Agent summary · not a journal entry'));
      const text = node('p', 'decision-text', decision.text || 'No decision text recorded.');
      body.append(meta, text);
      if (decision.text.length > CLAMP_CHARS && !search) {
        const open = state.expanded.has(key);
        text.classList.toggle('is-clamped', !open);
        const toggle = node('button', 'text-toggle', open ? 'Show less' : 'Show more');
        toggle.type = 'button';
        toggle.setAttribute('aria-expanded', String(open));
        toggle.addEventListener('click', () => {
          const expand = !state.expanded.has(key);
          if (expand) state.expanded.add(key); else state.expanded.delete(key);
          text.classList.toggle('is-clamped', !expand);
          toggle.textContent = expand ? 'Show less' : 'Show more';
          toggle.setAttribute('aria-expanded', String(expand));
        });
        body.append(toggle);
      }
      li.append(time, body);
      output.push(li);
    });
    feed.replaceChildren(...output);
    if (mode === 'filter') replay(feed, 'list-in');
  }
  function runMatches(run) {
    const search = query('log-search'), agent = $('run-agent').value, status = $('run-status').value;
    const matchingAgent = !agent || agentName(run.agent) === agent || run.logs.some((log) => agentName(log.agent) === agent);
    return matchingAgent && (!status || run.status === status)
      && (contains(search, run.id, run.title, run.summary, agentName(run.agent), run.status, ...run.errors)
        || run.logs.some((log) => contains(search, log.text, log.type, agentName(log.agent))));
  }
  function selectRun(run, reveal = false) {
    state.selectedRunId = run.id;
    state.selectedRun = run;
    state.runPicked = true;
    state.revealRun = reveal;
    state.detailFresh = true;
    state.logLimit = PAGE_SIZE;
    renderRuns();
    if (state.view === 'runs') syncHash(false);
  }
  function renderRuns() {
    if (!state.data) return;
    const runs = sorted(state.data.runs.filter(runMatches), 'start');
    const focusedRun = document.activeElement?.closest('.run-button')?.dataset.runId;
    const listPane = document.querySelector('.run-list-pane');
    const listScrollTop = listPane.scrollTop;
    setText('run-results', `${runs.length} matching run${runs.length === 1 ? '' : 's'} · ${Math.min(runs.length, state.runLimit)} shown`);
    $('more-runs').hidden = runs.length <= state.runLimit;
    // A deep-linked run that no longer exists falls back to the newest one.
    if (state.selectedRunId && !state.selectedRun && !state.data.runs.some((run) => run.id === state.selectedRunId)) {
      state.selectedRunId = null;
      state.runPicked = false;
    }
    if (!state.selectedRunId && runs.length) {
      state.selectedRunId = runs[0].id;
      state.selectedRun = runs[0];
      state.detailFresh = true;
    }
    if (state.selectedRunId) state.selectedRun = state.data.runs.find((run) => run.id === state.selectedRunId) || state.selectedRun;
    $('run-list').replaceChildren(...runs.slice(0, state.runLimit).map((run) => {
      const li = node('li');
      const button = node('button', 'run-button');
      button.type = 'button';
      button.dataset.runId = run.id;
      button.setAttribute('aria-pressed', String(run.id === state.selectedRunId));
      button.setAttribute('aria-controls', 'run-detail');
      const top = node('span', 'run-button-top');
      top.append(agentChip(run.agent));
      if (run.errors.length) top.append(node('span', 'badge negative', `${run.errors.length} error${run.errors.length === 1 ? '' : 's'}`));
      else if (run.status.toLowerCase() !== 'idle') top.append(statusBadge(run.status));
      const meta = node('span', 'run-button-meta');
      meta.append(timestamp(run.start), node('span', '', `${number(run.toolCalls)} tools`));
      button.append(top, node('strong', '', run.title || 'Untitled run'), meta);
      button.addEventListener('click', () => {
        selectRun(run);
        if (narrowRuns.matches) $('run-detail').scrollIntoView({ behavior: motionOK() ? 'smooth' : 'auto', block: 'start' });
      });
      li.append(button);
      return li;
    }));
    if (!runs.length) $('run-list').append(node('li', 'empty-state', state.data.runs.length ? 'No runs match these filters.' : 'No runs were returned.'));
    if (focusedRun) [...$('run-list').querySelectorAll('.run-button')].find((button) => button.dataset.runId === focusedRun)?.focus({ preventScroll: true });
    listPane.scrollTop = listScrollTop;
    if (state.revealRun) revealSelectedRun();
    renderRunDetail();
  }
  // Bring the selected run into the list's own scroll area without moving the page.
  function revealSelectedRun() {
    const listPane = document.querySelector('.run-list-pane');
    const selected = listPane.querySelector('.run-button[aria-pressed="true"]');
    if (!selected || !listPane.clientHeight) return;
    state.revealRun = false;
    const pane = listPane.getBoundingClientRect(), box = selected.getBoundingClientRect();
    if (box.top < pane.top || box.bottom > pane.bottom) listPane.scrollTop += box.top - pane.top - 16;
  }
  function renderRunDetail() {
    const target = $('run-detail'), run = state.selectedRun;
    if (!run) {
      target.replaceChildren(node('p', 'empty-state', 'Select a recorded run to inspect its summary and logs.'));
      return;
    }
    // Keep selection and detail scroll stable during automatic refreshes.
    const scrollTop = state.detailFresh ? 0 : target.scrollTop;
    const errorsOpen = target.querySelector('.run-errors')?.open || false;
    target.replaceChildren();
    const back = node('button', 'button run-back', 'Back to run list');
    back.type = 'button';
    back.addEventListener('click', () => {
      const pane = document.querySelector('.run-list-pane');
      pane.scrollIntoView({ behavior: motionOK() ? 'smooth' : 'auto', block: 'start' });
      pane.querySelector('.run-button[aria-pressed="true"]')?.focus({ preventScroll: true });
    });
    target.append(back);
    if (!state.data.runs.some((item) => item.id === run.id)) target.append(node('p', 'selected-run-note', 'This selected run is retained from the previous response and is not in the latest returned set.'));
    else if (!runMatches(run)) target.append(node('p', 'selected-run-note', 'Selected run retained. It does not match the current filters.'));
    const head = node('div', 'run-detail-head');
    head.append(agentChip(run.agent), statusBadge(run.status));
    target.append(head, node('h3', '', run.title || 'Untitled run'));
    const meta = node('div', 'run-detail-meta');
    const started = node('span', '', 'Started ');
    started.append(timestamp(run.start));
    const updated = node('span', '', 'Updated ');
    updated.append(timestamp(run.updatedAt));
    meta.append(started, updated, node('span', '', `${run.credits === null ? 'Unavailable' : shortNumber.format(run.credits)} credits`), node('span', '', `${number(run.toolCalls)} tool calls`));
    target.append(meta, node('p', 'mono', `Run ${run.id}`), node('p', 'eyebrow summary-label', 'SUMMARY'), node('p', 'run-summary', run.summary || 'No summary was returned for this run.'));
    if (run.errors.length) {
      const errors = node('details', 'run-errors');
      errors.open = errorsOpen;
      errors.append(node('summary', '', `${run.errors.length} reported error${run.errors.length === 1 ? '' : 's'}`));
      const list = node('ul');
      run.errors.forEach((error) => list.append(node('li', '', error)));
      errors.append(list);
      target.append(errors);
    }
    const search = query('log-search');
    const logs = [...run.logs].sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts)).filter((log) => contains(search, log.text, log.type, agentName(log.agent)));
    const heading = node('div', 'log-heading');
    heading.append(node('h4', '', 'Returned log entries'), node('span', 'footnote', `${logs.length} ${search ? 'matching' : 'returned'} · New York`));
    target.append(heading);
    if (run.logsTruncated) target.append(node('p', 'selected-run-note log-truncation-note', 'Earlier log entries were omitted. Only the latest 500 entries were retained for this run; search covers retained entries only.'));
    const list = node('ol', 'log-list');
    if (!logs.length) list.append(node('li', 'empty-state', search ? 'No log entries match the search. The run may match by title, summary or errors.' : 'No log entries were returned for this run.'));
    logs.slice(0, state.logLimit).forEach((log) => {
      const li = node('li', `log-entry log-${logTones[log.type] || 'neutral'}`);
      const metadata = node('div', 'log-meta');
      metadata.append(timestamp(log.ts, false, (value) => timeFormat.format(new Date(value))), node('span', `badge ${logTones[log.type] || 'neutral'}`, log.type || 'Log'), node('span', '', agentLabel(log.agent)));
      // Only contract text is displayed. Never render markdown/HTML or unknown tool payloads.
      li.append(metadata, node('pre', '', log.text));
      list.append(li);
    });
    target.append(list);
    if (logs.length > state.logLimit) {
      const more = node('button', 'button load-more', `Show more log entries (${Math.min(state.logLimit, logs.length)} of ${logs.length})`);
      more.type = 'button';
      more.addEventListener('click', () => { state.logLimit += PAGE_SIZE; renderRunDetail(); });
      target.append(more);
    }
    target.scrollTop = scrollTop;
    if (state.detailFresh) replay(target, 'detail-enter');
    state.detailFresh = false;
  }
  // Plain-language cadence for simple five-field cron expressions; anything else stays raw.
  function cronText(cron) {
    const parts = cron.trim().split(/\s+/);
    if (parts.length !== 5) return null;
    const expand = (field, min, max) => {
      const values = new Set();
      for (const part of field.split(',')) {
        const match = part.match(/^(\*|\d+)(?:-(\d+))?(?:\/(\d+))?$/);
        if (!match) return null;
        const from = match[1] === '*' ? min : Number(match[1]);
        const to = match[1] === '*' ? max : match[2] !== undefined ? Number(match[2]) : match[3] ? max : from;
        const every = match[3] ? Number(match[3]) : 1;
        if (from < min || to > max || from > to || every < 1) return null;
        for (let value = from; value <= to; value += every) values.add(value);
      }
      return [...values].sort((a, b) => a - b);
    };
    const minutes = expand(parts[0], 0, 59), hours = expand(parts[1], 0, 23);
    if (!minutes || !hours) return null;
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
    let days;
    if (parts[2] === '*' && parts[3] === '*') {
      days = parts[4] === '*' ? 'Daily' : parts[4] === '1-5' ? 'Weekdays' : /^[0-7](,[0-7])*$/.test(parts[4]) ? parts[4].split(',').map((value) => weekdays[value]).join(', ') : null;
    } else if (/^\d+$/.test(parts[2]) && /^\d+$/.test(parts[3]) && parts[4] === '*' && months[parts[3] - 1]) days = `Each ${months[parts[3] - 1]} ${parts[2]}`;
    if (!days) return null;
    const clock = (hour, minute) => `${String(hour).padStart(2, '0')}:${String(minute).padStart(2, '0')}`;
    const times = hours.flatMap((hour) => minutes.map((minute) => clock(hour, minute)));
    return times.length <= 3 ? `${days} at ${times.join(', ')}` : `${days} · ${times.length} runs, ${times[0]}–${times[times.length - 1]}`;
  }
  function renderSchedules() {
    const rows = $('schedule-rows');
    const now = Date.now();
    const schedules = state.data.schedules.map((schedule) => {
      const times = [...schedule.upcoming].sort((a, b) => Date.parse(a) - Date.parse(b));
      return { schedule, future: times.filter((time) => Date.parse(time) >= now), past: times.filter((time) => Date.parse(time) < now) };
    }).sort((a, b) => (a.future.length ? Date.parse(a.future[0]) : Infinity) - (b.future.length ? Date.parse(b.future[0]) : Infinity));
    if (!schedules.length) { emptyRow(rows, 5, 'No schedule records were returned.'); return; }
    rows.replaceChildren(...schedules.map(({ schedule, future, past }, index) => {
      const row = node('tr', index === 0 && future.length ? 'next-up' : '');
      const name = cell(row);
      name.append(node('span', 'cell-primary', schedule.name || 'Unnamed deployment'));
      if (index === 0 && future.length) name.append(node('span', 'badge info next-badge', 'Next up'));
      cell(row).append(agentChip(schedule.agent));
      cell(row).append(statusBadge(schedule.status));
      const cadence = cell(row);
      const plain = cronText(schedule.cron || '');
      if (plain) cadence.append(node('span', 'cell-primary cadence', plain));
      cadence.append(node('span', plain ? 'cell-secondary mono' : 'mono', `${schedule.cron || 'Cron unavailable'} · ${schedule.timezone === NY ? 'New York' : schedule.timezone || 'Timezone unavailable'}`));
      const upcoming = cell(row);
      if (future.length) {
        const next = node('div', 'next-run');
        next.append(timestamp(future[0]), node('span', 'badge neutral countdown', until(future[0])));
        upcoming.append(next);
        if (future.length > 1) {
          const later = node('span', 'cell-secondary', 'Then ');
          future.slice(1, 3).forEach((time, position) => {
            if (position) later.append(' · ');
            later.append(timestamp(time));
          });
          upcoming.append(later);
        }
      } else upcoming.append(node('span', 'muted', schedule.upcoming.length ? 'No later times returned' : 'No upcoming times returned'));
      if (past.length) {
        const passed = node('span', 'cell-secondary past-note', `${past.length} listed time${past.length === 1 ? ' has' : 's have'} passed · run not confirmed`);
        passed.title = past.map((time) => fullFormat.format(new Date(time))).join('\n');
        upcoming.append(passed);
      }
      return row;
    }));
  }
  function updateOverflow() {
    document.querySelectorAll('.table-scroll, .navigation').forEach((el) => el._overflow?.());
  }
  function watchOverflow(el) {
    el._overflow = () => {
      const max = el.scrollWidth - el.clientWidth;
      el.classList.toggle('fade-start', el.scrollLeft > 4);
      el.classList.toggle('fade-end', max - el.scrollLeft > 4);
      if (el.scrollLeft > 4) el.classList.add('was-scrolled');
    };
    el.addEventListener('scroll', el._overflow, { passive: true });
    if ('ResizeObserver' in window) new ResizeObserver(el._overflow).observe(el);
    el._overflow();
  }
  function renderAll() {
    renderAccount(); renderChart(); renderPositions(); syncFilters();
    renderOrders(); renderAgents(); renderDecisions(); renderRuns(); renderSchedules(); renderFreshness();
    updateOverflow();
  }
  // Share recorded facts with the Duck. Events are only raised between two successive API responses.
  function announceData(data, previous) {
    const filled = (order) => /^filled$/i.test(order.status);
    const detail = {
      equity: data.account.equity, returnPct: data.account.returnPct, agents: data.agents.length,
      decisions: data.decisions.length, vetoes: data.decisions.filter((d) => d.type === 'veto').length,
      fills: data.orders.items.filter(filled).length, events: []
    };
    if (previous) {
      const knownOrders = new Map(previous.orders.items.map((order) => [order.id, order]));
      data.orders.items.filter((order) => filled(order) && !(knownOrders.get(order.id) && filled(knownOrders.get(order.id))))
        .forEach((order) => detail.events.push({ kind: 'fill', text: `${order.side || 'Order'} ${order.symbol} · ${number(order.filledQty)} at ${money(order.avgFillPrice)}` }));
      const knownDecisions = new Set(previous.decisions.map(decisionKey));
      data.decisions.filter((d) => d.type === 'veto' && !knownDecisions.has(decisionKey(d)))
        .forEach((d) => detail.events.push({ kind: 'veto', text: `${agentLabel(d.agent)} vetoed ${d.symbol || 'an idea'}` }));
      const before = previous.account.equity, after = data.account.equity;
      if (before !== null && after !== null && Math.abs(after - before) >= .01) detail.events.push({ kind: after > before ? 'up' : 'down', text: `Recorded equity ${signedMoney(after - before)} since the last check` });
    }
    document.dispatchEvent(new CustomEvent('desk:data', { detail }));
  }
  function applyData(data, source) {
    // Until someone picks a run, follow the newest one unless they are already reading the list.
    if (!state.runPicked && (state.view !== 'runs' || state.source !== 'api')) state.selectedRunId = state.selectedRun = null;
    const previous = source === 'api' ? state.apiData : null;
    state.newOrders = new Set(previous ? data.orders.items.filter((order) => !previous.orders.items.some((known) => known.id === order.id)).map((order) => order.id) : []);
    const first = !state.data;
    state.data = data;
    state.source = source;
    state.error = null;
    document.body.classList.remove('is-loading');
    renderAll();
    if (first) replay($(`panel-${state.view}`), 'view-enter');
    state.newOrders = new Set();
    if (source === 'api') {
      announceData(data, previous);
      state.apiData = data;
    }
  }
  function idleLabel() { return IS_FILE ? 'Reload snapshot' : 'Refresh data'; }
  async function refresh(initial = false, manual = false) {
    if (state.busy) return;
    state.busy = true;
    state.lastAttempt = Date.now();
    const button = $('refresh');
    clearTimeout(state.refreshTimer);
    button.classList.remove('is-done', 'is-failed');
    button.disabled = true;
    button.setAttribute('aria-busy', 'true');
    setText('refresh-label', 'Refreshing…');
    renderFreshness();
    let outcome = null;
    try {
      const wantApi = IS_HTTP && !document.hidden;
      const api = wantApi ? requestJSON(API_URL).then((data) => ({ data }), (error) => ({ error })) : null;
      if (initial || IS_FILE) {
        // An optional snapshot must never block the real API or erase prior data.
        const snapshot = requestJSON('./snapshot.json', 4000).catch(() => null);
        // Give the API a moment before painting day-old numbers that would immediately be replaced.
        const early = api ? await Promise.race([api, sleep(SNAPSHOT_GRACE_MS).then(() => null)]) : null;
        if (!early?.data) {
          const saved = await snapshot;
          if (saved) { applyData(saved, 'snapshot'); renderFreshness(); }
        }
      }
      if (api) {
        const [result] = await Promise.all([api, manual ? sleep(450) : null]);
        if (result.data) {
          applyData(result.data, 'api');
          outcome = true;
          setText('announcer', state.data.stale ? 'Dashboard response loaded, but marked stale.' : 'Dashboard API data refreshed. Broker values remain recorded observations.');
        } else {
          state.error = result.error.code;
          outcome = false;
          setText('announcer', 'Refresh failed. Previous data, if available, is retained as stale.');
        }
      }
    } finally {
      state.busy = false;
      document.body.classList.remove('is-loading');
      button.disabled = false;
      button.removeAttribute('aria-busy');
      setText('refresh-label', idleLabel());
      renderFreshness();
      if (manual && outcome !== null) {
        button.classList.add(outcome ? 'is-done' : 'is-failed');
        setText('refresh-label', outcome ? 'Updated' : 'Refresh failed');
        state.refreshTimer = setTimeout(() => {
          button.classList.remove('is-done', 'is-failed');
          if (!state.busy) setText('refresh-label', idleLabel());
        }, 1800);
      }
    }
  }
  function parseHash() {
    const [view, ...rest] = decodeURIComponent(location.hash.slice(1)).split('/');
    return { view, run: rest.join('/') };
  }
  function syncHash(push) {
    const target = state.view === 'runs' && state.runPicked && state.selectedRunId ? `#runs/${encodeURIComponent(state.selectedRunId)}` : `#${state.view}`;
    if (location.hash === target || (!location.hash && state.view === 'overview')) return;
    try { history[push ? 'pushState' : 'replaceState'](null, '', target); } catch (_) { /* Sandboxed previews may deny history. */ }
  }
  function applyHash(initial = false) {
    const { view, run } = parseHash();
    if (view && !views[view]) return; // Other anchors, such as the skip link, are not views.
    if (view === 'runs' && run && run !== state.selectedRunId) {
      state.selectedRunId = run;
      state.selectedRun = state.data?.runs.find((item) => item.id === run) || null;
      state.runPicked = true;
      state.revealRun = true;
      state.detailFresh = true;
      if (state.data) renderRuns();
    }
    setView(view || 'overview', { push: false, animate: !initial });
  }
  function moveIndicator() {
    const navigation = document.querySelector('.navigation');
    const tab = navigation.querySelector('.nav-tab[aria-selected="true"]');
    const indicator = $('nav-indicator');
    if (!tab || !tab.offsetWidth) return;
    indicator.style.width = `${tab.offsetWidth}px`;
    indicator.style.height = `${tab.offsetHeight}px`;
    indicator.style.transform = `translate(${tab.offsetLeft}px, ${tab.offsetTop}px)`;
    if (!navigation.classList.contains('has-indicator')) {
      navigation.classList.add('has-indicator');
      requestAnimationFrame(() => requestAnimationFrame(() => indicator.classList.add('is-ready')));
    }
    // Keep the selected tab visible in the horizontal strip without scrolling the page.
    if (navigation.scrollWidth > navigation.clientWidth + 1) {
      navigation.scrollTo({ left: tab.offsetLeft - (navigation.clientWidth - tab.offsetWidth) / 2, behavior: motionOK() && indicator.classList.contains('is-ready') ? 'smooth' : 'auto' });
    }
  }
  function setView(view, { focus = false, push = true, animate = true } = {}) {
    if (!views[view]) return;
    const changed = state.view !== view;
    state.view = view;
    document.querySelectorAll('.nav-tab').forEach((tab) => {
      const selected = tab.dataset.view === view;
      tab.setAttribute('aria-selected', String(selected));
      tab.tabIndex = selected ? 0 : -1;
      $(tab.getAttribute('aria-controls')).hidden = !selected;
    });
    setText('page-title', views[view][0]);
    setText('page-description', views[view][1]);
    document.title = `${views[view][0]} · Wan's Assets`;
    moveIndicator();
    if (state.data && view === 'overview' && chartIsNarrow() !== state.chartNarrow) renderChart();
    updateOverflow();
    if (push) syncHash(true);
    if (changed) {
      window.scrollTo(0, 0);
      if (animate) {
        replay($(`panel-${view}`), 'view-enter');
        replay(document.querySelector('.page-header > div'), 'title-swap', 500);
      }
    }
    if (view === 'runs' && state.revealRun) revealSelectedRun();
    if (focus) $(`panel-${view}`).focus({ preventScroll: true });
  }
  function bindEvents() {
    const tabs = [...document.querySelectorAll('.nav-tab')];
    tabs.forEach((tab, index) => {
      tab.addEventListener('click', () => setView(tab.dataset.view));
      tab.addEventListener('keydown', (event) => {
        let next = index;
        if (['ArrowDown', 'ArrowRight'].includes(event.key)) next = (index + 1) % tabs.length;
        else if (['ArrowUp', 'ArrowLeft'].includes(event.key)) next = (index + tabs.length - 1) % tabs.length;
        else if (event.key === 'Home') next = 0;
        else if (event.key === 'End') next = tabs.length - 1;
        else return;
        event.preventDefault();
        tabs[next].focus();
        setView(tabs[next].dataset.view);
      });
    });
    const mobile = matchMedia('(max-width: 760px)');
    const orientation = () => {
      document.querySelector('.navigation').setAttribute('aria-orientation', mobile.matches ? 'horizontal' : 'vertical');
      moveIndicator();
    };
    orientation();
    mobile.addEventListener('change', orientation);
    window.addEventListener('resize', () => {
      moveIndicator();
      if (state.data && chartIsNarrow() !== state.chartNarrow) renderChart();
    });
    document.fonts?.ready.then(moveIndicator);
    document.querySelectorAll('.table-scroll, .navigation').forEach(watchOverflow);
    window.addEventListener('popstate', () => applyHash());
    window.addEventListener('hashchange', () => applyHash());
    document.querySelectorAll('form').forEach((form) => form.addEventListener('submit', (event) => event.preventDefault()));
    $('refresh').addEventListener('click', () => refresh(false, true));
    ['order-search', 'order-status'].forEach((id) => $(id).addEventListener('input', renderOrders));
    ['decision-search', 'decision-agent', 'decision-source'].forEach((id) => $(id).addEventListener('input', () => { state.decisionLimit = PAGE_SIZE; renderDecisions('filter'); }));
    ['log-search', 'run-agent', 'run-status'].forEach((id) => $(id).addEventListener('input', () => {
      state.runLimit = PAGE_SIZE;
      state.logLimit = PAGE_SIZE;
      if (!state.runPicked) state.selectedRunId = state.selectedRun = null;
      renderRuns();
    }));
    $('more-decisions').addEventListener('click', () => { state.decisionLimit += PAGE_SIZE; renderDecisions('more'); });
    $('more-runs').addEventListener('click', () => { state.runLimit += PAGE_SIZE; renderRuns(); });
    $('snapshot-file').addEventListener('change', async (event) => {
      const file = event.target.files[0];
      if (!file || !IS_FILE || state.busy) return;
      try {
        const data = JSON.parse(await file.text());
        if (!validDashboard(data)) throw new DashboardError('format');
        applyData(data, 'snapshot');
        renderFreshness();
        setText('announcer', 'Supplied snapshot loaded. This is a local file preview, not an API refresh.');
      } catch (_) {
        state.error = 'format';
        renderFreshness();
        setText('announcer', 'Snapshot could not be verified. Previous values are retained as stale.');
      }
      event.target.value = '';
    });
    // Number keys switch views, U refreshes (R belongs to the Duck rain) and / jumps to the current view's search.
    document.addEventListener('keydown', (event) => {
      if (event.defaultPrevented || event.isComposing || event.repeat || event.ctrlKey || event.metaKey || event.altKey || document.querySelector('dialog[open]')
        || event.target?.closest?.('input, textarea, select, [contenteditable]:not([contenteditable="false"]), [role="textbox"]')) return;
      const position = '123456'.indexOf(event.key);
      if (event.key.length === 1 && position >= 0) setView(viewOrder[position]);
      else if (event.key === 'u' || event.key === 'U') refresh(false, true);
      else if (event.key === '/') {
        const field = $(`panel-${state.view}`).querySelector('input[type="search"]');
        if (!field) return;
        event.preventDefault();
        field.focus();
      }
    });
    document.addEventListener('visibilitychange', () => {
      renderFreshness();
      if (!document.hidden && IS_HTTP && (!state.data || Date.now() - state.lastAttempt >= REFRESH_MS)) refresh();
    });
  }

  document.body.classList.add('is-loading');
  bindEvents();
  renderAgents();
  narrowRuns.addEventListener('change', renderAgentFlow);
  applyHash(true);
  refresh(true);
  setInterval(() => {
    if (document.hidden) return;
    renderFreshness();
    if (state.data) renderSchedules();
    if (IS_HTTP) refresh();
  }, REFRESH_MS);
})();

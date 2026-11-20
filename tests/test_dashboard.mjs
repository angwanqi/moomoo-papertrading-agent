import test from 'node:test';
import assert from 'node:assert/strict';
import { ACCOUNT, number, clean, summarizeSession, assemble, createDeskService } from '../functions/desk.mjs';
import { createHandler } from '../functions/handler.mjs';
import { createCloudAgentsClient } from '../functions/cloud-agents.mjs';
const title = 'Moomoo x Qoder AI Paper Trading Agent Challenge';
const session = { id: 'sess_test', agent: { id: 'agent_test', name: 'trader' }, status: 'idle', created_at: '2026-11-18T14:00:00Z', updated_at: '2026-11-18T14:01:00Z', usage: { total_credits: 1 } };
let seq = 0;
function pair(name, input, data, extra = {}) {
  const id = `evt_${++seq}`, ts = new Date(Date.parse('2026-11-18T14:00:00Z') + seq * 1000).toISOString();
  return [{ id, type: 'agent.mcp_tool_use', name, input, created_at: ts }, { id: id + 'r', type: 'agent.mcp_tool_result', mcp_tool_use_id: id, processed_at: ts,
    content: [{ type: 'text', text: JSON.stringify({ ret_code: 0, data, ...extra }) }] }];
}
function verified() { return pair('sim_trade_account_list', {}, { accounts: [{ account_id: ACCOUNT, account_title: title }] }); }
function summary(events) { return summarizeSession(session, events); }
test('missing and invalid numbers remain unavailable; zero stays zero', () => {
  for (const v of [null, undefined, '', 'NaN', Infinity]) assert.equal(number(v), null);
  assert.equal(number('0'), 0);
});
test('broker data requires exact paper account and account-list confirmation', () => {
  assert.equal(summary(pair('sim_trade_cash_info', { acc_id: ACCOUNT }, { total_asset: '90000' })).broker.length, 0);
  for (const account of ['other', 'x5829751', '58297510']) assert.equal(summary([...verified(), ...pair('sim_trade_cash_info', { acc_id: account }, { total_asset: '90000' })]).broker.length, 0);
  assert.equal(summary([...verified(), ...pair('sim_trade_cash_info', { acc_id: ACCOUNT }, { total_asset: '90000', account_id: 'other' })]).broker.length, 0);
});
test('live-account tools and order mutations never become financial data', () => {
  for (const tool of ['trading_account_cash', 'sim_trade_input_order', 'sim_trade_cancel_order']) assert.equal(summary([...verified(), ...pair(tool, { acc_id: ACCOUNT }, { total_asset: '90000' })]).broker.length, 0);
});
test('failed broker results are not successful empty snapshots', () => {
  const events = [...verified(), ...pair('sim_trade_position_list', { acc_id: ACCOUNT }, { positions: [] }, { ret_code: 1 })];
  assert.equal(summary(events).broker.length, 0);
});
test('latest verified empty positions correctly clears older holdings', () => {
  const s = summary([...verified(), ...pair('sim_trade_position_list', { acc_id: ACCOUNT }, { positions: [{ symbol: 'TEST', qty: '2', profit: '1' }] }), ...pair('sim_trade_position_list', { acc_id: ACCOUNT }, { positions: [] })]);
  const d = assemble({ sessions: [s] }); assert.deepEqual(d.positions.items, []); assert.ok(d.positions.asOf);
});
test('financial metrics use observed values and never invent realized or day P&L', () => {
  const s = summary([...verified(), ...pair('sim_trade_cash_info', { acc_id: ACCOUNT }, { total_asset: '99835.938', balance: '85094.666', long_mv: '14741.272', realized_profit: null }),
    ...pair('sim_trade_position_list', { acc_id: ACCOUNT }, { positions: [{ symbol: 'TJX', qty: '104', profit: '-163.072' }] })]);
  const d = assemble({ sessions: [s] }); assert.ok(Math.abs(d.account.pnl + 164.062) < 0.00001);
  assert.equal(d.account.unrealizedPnl, null); assert.equal(d.positions.pnl, -163.072);
  assert.equal(d.account.realizedPnl, null); assert.equal(d.account.dayPnl, null);
});
test('unknown order statuses remain raw and paginated history is marked partial', () => {
  const s = summary([...verified(), ...pair('sim_trade_history_order_list', { acc_id: ACCOUNT }, { orders: [{ order_id: 'o', qty: '3', cum_qty: '0', status: 99 }] }, { pagination: { has_more: true } })]);
  const d = assemble({ sessions: [s] }); assert.equal(d.orders.partial, true); assert.equal(d.orders.items[0].status, 'Broker status 99');
});
test('logs do not expose raw tool arguments/results or model reasoning', () => {
  const s = summarizeSession(session, [{ id:'u', type:'agent.tool_use', name:'Bash', input:{ command:'secret-value' } },
    { type:'agent.tool_result', tool_use_id:'u', content:[{type:'text',text:'secret-value'}] },
    { type:'agent.thinking', content:[{type:'text',text:'private-reasoning'}] },
    { type:'agent.message', content:[{type:'text',text:'Bearer abc123 and known-secret'}] }], ['known-secret']);
  assert.ok(!JSON.stringify(s.logs).includes('secret-value')); assert.ok(!JSON.stringify(s.logs).includes('private-reasoning'));
  assert.ok(!s.summary.includes('abc123')); assert.ok(!s.summary.includes('known-secret'));
  assert.ok(!clean('TOKEN=supersecret').includes('supersecret'));
});
test('quoted secret fields are redacted in summaries and broker order notes', () => {
  const secretText = '{"QODER_PAT":"sensitive-pat", "api_key": "sensitive-key"}';
  assert.ok(!clean(secretText).includes('sensitive-'));
  const s = summary([...verified(), ...pair('sim_trade_history_order_list', { acc_id: ACCOUNT }, { orders: [{ order_id: 'secret-order', text: secretText }] })]);
  assert.ok(!JSON.stringify(assemble({sessions:[s]})).includes('sensitive-'));
});
test('filtered and empty order queries preserve previously observed orders', () => {
  const s = summary([...verified(),
    ...pair('sim_trade_history_order_list', { acc_id: ACCOUNT, market:100 }, { orders:[{order_id:'a',symbol:'AAA',status:4,qty:'1',cum_qty:'1'}] }, {pagination:{has_more:false}}),
    ...pair('sim_trade_history_order_list', { acc_id: ACCOUNT, market:200 }, { orders:[{order_id:'b',symbol:'BBB'}] }, {pagination:{has_more:false}}),
    ...pair('sim_trade_history_order_list', { acc_id: ACCOUNT, start_date:'2026-11-19' }, { orders:[] }, {pagination:{has_more:false}})]);
  const d = assemble({sessions:[s]});
  assert.equal(d.orders.partial,true); assert.deepEqual(d.orders.items.map(o=>o.id).sort(),['a','b']);
  assert.equal(d.orders.scope.start_date,'2026-11-19');
  assert.ok(d.orders.items.every(o => o.observedAt < d.orders.asOf));
  assert.notEqual(d.orders.items[0].observedAt,d.orders.items[1].observedAt);
});
test('empty market-filtered holdings do not imply zero account unrealized P&L', () => {
  const s = summary([...verified(), ...pair('sim_trade_cash_info',{acc_id:ACCOUNT},{total_asset:'99000'}),
    ...pair('sim_trade_position_list',{acc_id:ACCOUNT,market:100},{positions:[]})]);
  const d = assemble({sessions:[s]}); assert.equal(d.positions.pnl,0); assert.equal(d.account.unrealizedPnl,null);
});
test('observed drawdown uses only equity at or before the broker observation', () => {
  const d = assemble({sessions:[{...summary([]),broker:[{kind:'cash',ts:'2026-11-18T14:00:00.000Z',equity:99000}]}],
    equity:[{ts:'2026-11-18T13:00:00Z',equity:101000},{ts:'2026-11-19T13:00:00Z',equity:110000}],risk:{drawdownKillPct:8}});
  assert.ok(Math.abs(d.risk.observedDrawdownPct - 2000/101000*100)<1e-8);
});
const config = { siteId: 'site_test', agents: [{ id:'agent_test', name:'trader' }], deployments:[], memoryStore:'store_test' };
test('invalid journal timestamps are skipped without invalidating other data', () => {
  const decision = {ts:'2026-11-18T15:00:00Z',agent:'trader',symbol:'TJX',type:'hold',text:'Recorded decision',source:'journal'};
  const d = assemble({decisions:[decision,{...decision,ts:null},{...decision,ts:'invalid'},{...decision,ts:undefined}]});
  assert.equal(d.decisions.length,1); assert.equal(d.decisions[0].ts,'2026-11-18T15:00:00.000Z');
  assert.ok(d.warnings.some(w=>w.includes('invalid timestamps')));
});
test('log truncation is flagged while retaining the latest entries', () => {
  const s = summary(Array.from({length:501},(_,i)=>({type:'agent.message',created_at:new Date(Date.parse('2026-11-18T14:00:00Z')+i*1000).toISOString(),content:[{type:'text',text:`Entry ${i}`}]})));
  assert.equal(s.logsTruncated,true); assert.equal(s.logs.length,500); assert.equal(s.logs[0].text,'Entry 1'); assert.equal(s.logs.at(-1).text,'Entry 500');
});
test('cloud transport rejects writes before any network access', async () => {
  let calls = 0; const client = createCloudAgentsClient({ origin:'https://api.qoder.com', getToken:()=> 'fixture', fetchImpl:async()=> {calls++;} });
  await assert.rejects(client.request('/api/v1/cloud/sessions', {method:'POST',body:{}}));
  await assert.rejects(client.request('https://example.com/'));
  assert.equal(calls, 0);
});
test('cloud handler requires identity before reading any data and rejects writes', async () => {
  let calls = 0; const handler = createHandler({ get:async()=> {calls++; return {ok:true};} }, config);
  assert.equal((await handler(new Request('https://site/functions/v1/app?action=dashboard'))).status,401);
  assert.equal((await handler(new Request('https://site/functions/v1/app?action=dashboard',{headers:{'x-qoder-user-context':'malformed'}}))).status,403);
  assert.equal((await handler(new Request('https://site/functions/v1/app?action=dashboard',{method:'POST'}))).status,405);
  assert.equal((await handler(new Request('https://site/functions/v1/app?action=dashboard&url=https://evil'))).status,404);
  assert.equal(calls,0);
});
test('another site context cannot read the challenge data', async () => {
  const context = Buffer.from(JSON.stringify({user_id:'fixture',site_id:'other_site',host_id:'h',name:'',picture:'',session_expires_at:Math.floor(Date.now()/1000)+60})).toString('base64url');
  const handler = createHandler({get:async()=> {throw new Error('must not call');}}, config);
  assert.equal((await handler(new Request('https://site/functions/v1/app?action=dashboard',{headers:{'x-qoder-user-context':context}}))).status,403);
});
test('concurrent dashboard requests share one refresh and cached responses', async () => {
  let calls = 0;
  const service = createDeskService({config,request:async path=> {calls++; if(path.includes('/agents/'))return {version:1};return {data:[],has_more:false};}});
  const [a,b] = await Promise.all([service.get(),service.get()]); const count = calls;
  assert.equal(a,b); assert.equal(a.stale,false); await service.get(); assert.equal(calls,count);
});
test('upstream failure preserves stale timestamp rather than pretending fresh', async () => {
  const seed = {dashboard:assemble({fetchedAt:'2026-11-18T00:00:00Z'})};
  const service = createDeskService({config,seed,request:async()=> {throw new Error('secret upstream');}});
  const d = await service.get(); assert.equal(d.stale,true); assert.equal(d.fetchedAt,seed.dashboard.fetchedAt); assert.ok(!JSON.stringify(d).includes('secret upstream'));
});
test('a missing session-log cache entry is retried after partial failure', async () => {
  let clock = new Date('2026-11-18T15:00:00Z'), eventCalls = 0;
  const service = createDeskService({config,now:()=>clock,request:async path=> {
    if(path.startsWith('/api/v1/cloud/sessions?')) return {data:[session],has_more:false};
    if(path.includes('/events')) {eventCalls++; if(eventCalls===1)throw new Error('offline');return {data:[],has_more:false};}
    if(path.includes('/agents/'))return {version:1}; return {data:[],has_more:false};
  }});
  assert.equal((await service.get()).stale,true);clock = new Date(clock.getTime()+60000);assert.equal((await service.get()).stale,false);assert.equal(eventCalls,2);
});

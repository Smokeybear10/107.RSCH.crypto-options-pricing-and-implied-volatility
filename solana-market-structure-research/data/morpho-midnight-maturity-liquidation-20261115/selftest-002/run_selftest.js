// Synthetic self-test for probe 002 (no network): runs the frozen worker under a virtual clock against mocked API/RPC responses.
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm'), crypto = require('crypto');
const variant = process.argv[2] || 'normal', outdir = process.argv[3];
const study = path.resolve(__dirname, '..');
const src = fs.readFileSync(path.join(study, 'morpho_probe_002_worker.js'), 'utf8');
const FX = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixture.json'), 'utf8'));
const MID = '0xadedd8ab6de832766fedf0fac4992e5c4d3ea18a', WETH = '0x4200000000000000000000000000000000000006', USDC = '0x833589fcd6edb6e08f4c7c32d4f71b54bda02913';
const WO = '0xfea2d58cefcb9fcb597723c6bae66ffe4193afe4', UO = '0x4429112b3c00b40cf295db81cfcde39d7d5adc1d';
const FACTORY = '0x33128a8fc17869897dce68ed026d694621f6fdfd', QUOTER = '0x3d4e44eb1374240ce5f1b871ab261cd16335b76a', GPO = '0x420000000000000000000000000000000000000f';
let vt = Date.UTC(2026, 10, 15, 17, 10, 0); const timers = new Map(); let tid = 0; const msgs = []; const seenUrls = [];
const r = (status, obj) => ({ status, headers: { get: () => null }, text: async () => (typeof obj === 'string' ? obj : JSON.stringify(obj)) });
const u = (n) => '0x' + n.toString(16).padStart(40, '0');
const pos = (user, debt, w, us) => ({ chain_id: 8453, user_address: user, type: 'borrow', credit: '0', pending_fee: '0', debt: String(debt),
  collaterals: [].concat(w ? [{ token: WETH, amount: String(w) }] : [], us ? [{ token: '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913', amount: String(us) }] : []) });
const E18 = 10n ** 18n;
const ns = variant === 'nosizable';
const P = {};
P[FX.L[0].market_id] = { p0: [pos(u(0xa11), 43, 143923802887169n, 0)], c0: null };
P[FX.L[1].market_id] = { p0: [], c0: null };
P[FX.L[2].market_id] = { p0: [], c0: null };
P[FX.U[0].api.market_id] = { p0: ns ? [pos(u(0xd), 500000, 10n ** 15n, 0)] : [pos(u(0xa), 5000000000, 25n * E18 / 10n, 0), pos(u(0xb), 1500000000, 0, 2000000000), pos(u(0xc), 200000000, E18 / 5n, 50000000), pos(u(0xd), 500000, 10n ** 15n, 0)], c0: null };
P[FX.U[1].api.market_id] = ns ? { p0: [pos(u(0xe), 400000, 3n * E18 / 1000n, 0)], c0: null } : { p0: [pos(u(0xe), 400000000, 3n * E18 / 10n, 0), pos(u(0xf), 300000000, E18 / 4n, 0)], c0: 'cb1', cb1: [pos(u(0x10), 120000000, E18 / 10n, 0), pos(u(0x11), 50000000, E18 / 20n, 0)], ccb1: null };
P[FX.U[3].api.market_id] = { p0: [pos(u(0x12), 1000000, 10n ** 15n, 0)], c0: 'cd1', cd1: [], ccd1: null };
P[FX.U[4].api.market_id] = { p0: ns ? [] : [pos(u(0x13), 250000000, E18 / 5n, 0)], c0: null };
FX.EXTRA.forEach((x, i) => { P[x.api.market_id] = { p0: [pos(u(0x100 + i), 500000000, 3n * E18 / 10n, 0)], c0: 'e1', e1: [pos(u(0x100 + i), 500000000, 3n * E18 / 10n, 0)], ce1: 'e1' }; });
const allPos = (id) => { const e = P[id] || {}; return [].concat(e.p0 || [], e.cb1 || [], e.cd1 || [], e.e1 || []); };
const mkt = (id) => { const l = FX.L.find((x) => x.market_id.toLowerCase() === id); if (l) return { id: l.market_id, cols: [WETH, USDC], code: l.code };
  const x = FX.U.concat(FX.EXTRA).find((y) => y.api.market_id.toLowerCase() === id); return x ? { id: x.api.market_id, cols: x.api.collaterals.map((c) => c.token.toLowerCase()), code: x.code } : null; };
const W = (n) => BigInt(n).toString(16).padStart(64, '0');
async function mock(url, opts) {
  seenUrls.push(url);
  if (url.startsWith('https://api.morpho.org/v0/midnight/markets?')) {
    if (variant === 'budget') return r(200, { cursor: 'more', data: FX.EXTRA.map((x) => x.api) });
    return r(200, { cursor: 'next1', data: FX.U.map((x) => x.api) });
  }
  const m = url.match(/markets[/](0x[0-9a-f]{64})[/](positions|state)/i);
  if (m) {
    if (m[2] === 'state') return r(200, { data: { chain_id: 8453, market_id: m[1], total_units: '77860', last_indexed_block: seenUrls.filter((x) => x.includes('/state')).length > 1 ? '38000020' : '38000000' } });
    if (variant === 'http429' && m[1] === FX.U[0].api.market_id) return r(429, { error: 'rate limited' });
    const e = P[m[1]]; if (!e) throw new Error('unexpected market ' + m[1]);
    const c = (url.match(/cursor=([^&]+)/) || [])[1];
    if (!c) return r(200, { cursor: e.c0, data: e.p0 });
    return r(200, { cursor: e['c' + c] === undefined ? null : e['c' + c], data: e[c] || [] });
  }
  if (url === 'https://mainnet.base.org') {
    const b = JSON.parse(opts.body), p = b.params; const res = (x) => r(200, { jsonrpc: '2.0', id: 1, result: x });
    if (b.method === 'eth_chainId') return res('0x2105');
    if (b.method === 'eth_getBlockByNumber') {
      if (p[0] === 'latest') return res({ number: '0x' + (38000025).toString(16), timestamp: '0x' + Math.floor(vt / 1000 - 1).toString(16), baseFeePerGas: '0x4c4b40' });
      return res({ number: p[0], timestamp: '0x' + (1793374417).toString(16) });
    }
    if (b.method === 'eth_getCode') { const mm = [FX.L.map((x) => ({ id: x.market_id, code: x.code })), FX.U.concat(FX.EXTRA).map((x) => ({ id: x.api.market_id, code: x.code }))].flat()
      .find((x) => ('0x' + x.id.slice(-40)).toLowerCase() === p[0].toLowerCase()); return res(mm ? mm.code : '0x'); }
    if (b.method === 'eth_getTransactionReceipt') {
      const t0 = FX.liq_topic0, pad = (a) => '0x' + a.slice(2).toLowerCase().padStart(64, '0'), cal = '0x5ac9bc14376bf2727c6211960cf3cec1e2f295bd';
      const data = '0x' + [cal, 456076197112831n, 1001899n, 1n, cal, cal, 0n, 0n, 0n].map((x) => typeof x === 'string' ? x.slice(2).padStart(64, '0') : W(x)).join('');
      return res({ status: '0x1', blockNumber: '0x3600000', from: '0x1111111111111111111111111111111111111111', to: '0x5ac9bc14376bf2727c6211960cf3cec1e2f295bd', gasUsed: '0x3d090',
        effectiveGasPrice: '0x5b8d80', l1Fee: '0x2540be400', operatorFeeScalar: '0x0', operatorFeeConstant: '0x0',
        logs: [{ address: '0xAdedD8ab6dE832766Fedf0FaC4992E5C4D3EA18A', topics: [t0, '0x2e7a025cb626e8b69a1e8ca9de0bc249b2c75a3300339494d39865990eef5435', pad(WETH), pad('0xa6e73e41c5bd60c998718f243d99dbdac44b8b6a')], data }] });
    }
    if (b.method === 'eth_call') {
      const d = p[0].data.toLowerCase(), to = p[0].to.toLowerCase();
      if (to === MID && (d.startsWith('0x93af51c2') || d.startsWith('0xecdcc72d'))) {
        const id = '0x' + d.slice(10, 74), user = '0x' + d.slice(98, 138), M = mkt(id);
        const q = allPos(M.id).find((x) => x.user_address.toLowerCase() === user);
        if (d.startsWith('0x93af51c2')) return res('0x' + W(q ? (BigInt(q.debt) - (variant === 'mismatch' && user === u(0xa) ? 1000000n : 0n)) : 0n));
        const idx = Number(BigInt('0x' + d.slice(138, 202))), tok = M.cols[idx];
        const c = q ? q.collaterals.find((x) => x.token.toLowerCase() === tok) : null; return res('0x' + W(c ? BigInt(c.amount) : 0n));
      }
      if (d === '0xa035b1fe') return res('0x' + W(to === WO ? 3000n * 10n ** 24n : 10n ** 36n));
      if (to === FACTORY && d.startsWith('0x1698ee82')) { const fee = Number(BigInt('0x' + d.slice(138, 202))); return res('0x' + W(BigInt(FX.pools[String(fee)] || '0x0'))); }
      if (to === QUOTER && d.startsWith('0xc6a5026a')) {
        if (variant === 'rpcerror') return r(200, { jsonrpc: '2.0', id: 1, error: { code: 3, message: 'execution reverted' } });
        const amt = BigInt('0x' + d.slice(138, 202)), fee = BigInt('0x' + d.slice(202, 266)), out = amt * (fee === 500n ? 2990n : 2985n) / 10n ** 12n;
        return res('0x' + W(out) + W(3400000000000000000000000n) + W(2n) + W(95000n));
      }
      if (to === GPO && d.startsWith('0xf1c7a58b')) return res('0x' + W(12345678901n));
      if (to === GPO && d.startsWith('0x275aedd2')) return res('0x' + W(0n));
    }
  }
  throw new Error('unexpected ' + url + ' ' + (opts && opts.body));
}
class VDate extends Date { constructor(...a) { if (a.length) super(...a); else super(vt); } static now() { return vt; } }
const ctx = { console, TextEncoder, crypto: globalThis.crypto, CompressionStream, Response, Blob, AbortController, Date: VDate, BigInt,
  setTimeout: (fn, ms) => { const id = ++tid; timers.set(id, { t: vt + Math.max(0, ms || 0), fn, id }); return id; }, clearTimeout: (id) => timers.delete(id),
  postMessage: (m) => msgs.push(m), fetch: (x, o) => { vt += 150; return mock(x, o); } };
ctx.self = ctx; vm.createContext(ctx); vm.runInContext('(' + src + ')()', ctx);
(async () => {
  ctx.self.onmessage({ data: { cmd: 'start', worker_sha256: 'selftest', launcher_sha256: 'selftest', lst_instance: 'selftest' } });
  for (let g = 0; g < 200000; g++) {
    for (let k = 0; k < 20; k++) await new Promise((x) => setImmediate(x));
    if (msgs.some((m) => m.type === 'done' || m.type === 'final_error')) break;
    if (!timers.size) { await new Promise((x) => setTimeout(x, 5)); continue; }
    const nx = [...timers.values()].sort((a, b) => a.t - b.t || a.id - b.id)[0]; timers.delete(nx.id); vt = Math.max(vt, nx.t); nx.fn();
  }
  const done = msgs.find((m) => m.type === 'done'); if (!done) { console.log('NO DONE', JSON.stringify(msgs.slice(-2)).slice(0, 500)); process.exit(1); }
  fs.mkdirSync(outdir, { recursive: true });
  const PART = 249000, n = Math.ceil(done.enc.length / PART);
  for (let k = 0; k < n; k++) {
    const part = done.enc.slice(k * PART, (k + 1) * PART), ps = crypto.createHash('sha256').update(part, 'utf8').digest('hex');
    const s = 'MORP2 ' + k + ' ' + n + ' ' + done.gz_bytes + ' ' + done.gz_sha256 + ' ' + done.raw_sha256 + ' ' + ps + ' ' + part.length + '|' + part + (part.length < 90000 ? 'x'.repeat(90000 - part.length) : '');
    fs.writeFileSync(path.join(outdir, 'part' + k + '.txt'), JSON.stringify([{ type: 'text', text: JSON.stringify(s) + '\n(captured at origin selftest)' }]));
  }
  console.log(JSON.stringify({ variant, reads: done.summary.reads, stopped: done.summary.stopped, skips: done.summary.skips, quote_status: done.summary.quote_status, parts: n }));
})();

// Synthetic self-test for probe 001 (no network): runs the frozen worker under a virtual clock against mocked API/RPC responses.
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm'), crypto = require('crypto');
const variant = process.argv[2] || 'normal', outdir = process.argv[3];
const study = path.resolve(__dirname, '..');
const src = fs.readFileSync(path.join(study, 'morpho_probe_001_worker.js'), 'utf8');
const FX = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixture.json'), 'utf8'));
let vt = Date.UTC(2026, 10, 15, 9, 30, 0); const timers = new Map(); let tid = 0; const msgs = [];
const r = (status, obj) => ({ status, headers: { get: () => null }, text: async () => (typeof obj === 'string' ? obj : JSON.stringify(obj)) });
const users = ['0xAaAa000000000000000000000000000000000001', '0xbbbb000000000000000000000000000000000002'];
async function mock(url, opts) {
  if (url.startsWith('https://api.morpho.org/v0/midnight/markets?')) { if (variant === 'cors') throw new TypeError('Failed to fetch'); return r(200, { cursor: null, data: FX.map((f) => f.api) }); }
  const m = url.match(/markets\/(0x[0-9a-f]{64})\/(positions|state|transactions)/i);
  if (m) {
    if (m[2] === 'positions') return r(200, { cursor: variant === 'trunc' ? 'abc' : null, data: m[1] === FX[0].api.market_id ? [
      { chain_id: 8453, market_id: m[1], user_address: users[0], loan_token: FX[0].api.loan_token, maturity: FX[0].api.maturity, type: 'borrow', credit: '0', pending_fee: '0', debt: '5000000000', collaterals: [{ token: '0x4200000000000000000000000000000000000006', amount: '2500000000000000000' }], created_at: 1794600000, loss_factor: '0', last_loss_factor: '0' },
      { chain_id: 8453, market_id: m[1], user_address: users[1], loan_token: FX[0].api.loan_token, maturity: FX[0].api.maturity, type: 'borrow', credit: '0', pending_fee: '0', debt: '700000', collaterals: [{ token: '0x4200000000000000000000000000000000000006', amount: '1000000000000000' }], created_at: 1794610000, loss_factor: '0', last_loss_factor: '0' }] : [] });
    if (m[2] === 'state') return r(200, { data: { chain_id: 8453, market_id: m[1], total_units: '999', last_indexed_block: '38000000' } });
    return r(200, { cursor: null, data: url.includes('full_liquidation') ? [{ id: '0038000000-abc-000001:1', chain_id: 8453, market_id: m[1], event_type: 'full_liquidation', tx_hash: '0x' + '1'.repeat(64), data: { borrower: users[0], repaid: '1' }, created_at: 1794731000 }] : [] });
  }
  if (url === 'https://mainnet.base.org') {
    const b = JSON.parse(opts.body), p = b.params; const res = (x) => r(200, { jsonrpc: '2.0', id: 1, result: x });
    if (b.method === 'eth_chainId') return res('0x2105');
    if (b.method === 'eth_getBlockByNumber') return res({ number: '0x' + (38000003).toString(16), timestamp: '0x' + Math.floor(vt / 1000 - 1).toString(16) });
    if (b.method === 'eth_gasPrice') return res('0x' + (5000000).toString(16));
    if (b.method === 'eth_getCode') { if (p[0].toLowerCase() === '0xadedd8ab6de832766fedf0fac4992e5c4d3ea18a') return res('0x6080604052'); const f = FX.find((x) => ('0x' + x.api.market_id.slice(-40)).toLowerCase() === p[0].toLowerCase()); return res(f ? f.code : '0x'); }
    if (b.method === 'eth_call') {
      const d = p[0].data, to = p[0].to.toLowerCase(); const w = (n) => '0x' + BigInt(n).toString(16).padStart(64, '0');
      if (d === '0x313ce567') return res(w(to === '0x833589fcd6edb6e08f4c7c32d4f71b54bda02913' ? 6 : 18));
      if (d === '0xa035b1fe') return res(w(3000n * 10n ** 24n));
      if (d.startsWith('0x93af51c2')) return res(w(variant === 'mismatch' ? 4000000000 : 5000000000));
      if (d.startsWith('0xecdcc72d')) return res(w(2500000000000000000n));
    }
  }
  throw new Error('unexpected ' + url);
}
class VDate extends Date { constructor(...a) { if (a.length) super(...a); else super(vt); } static now() { return vt; } }
const ctx = { console, TextEncoder, crypto: globalThis.crypto, CompressionStream, Response, Blob, AbortController, Date: VDate, BigInt,
  setTimeout: (fn, ms) => { const id = ++tid; timers.set(id, { t: vt + Math.max(0, ms || 0), fn, id }); return id; }, clearTimeout: (id) => timers.delete(id),
  postMessage: (m) => msgs.push(m), fetch: (u, o) => mock(u, o) };
ctx.self = ctx; vm.createContext(ctx); vm.runInContext('(' + src + ')()', ctx);
(async () => {
  ctx.self.onmessage({ data: { cmd: 'start', worker_sha256: 'selftest', launcher_sha256: 'selftest', lst_instance: 'selftest' } });
  for (let g = 0; g < 100000; g++) {
    for (let k = 0; k < 20; k++) await new Promise((x) => setImmediate(x));
    if (msgs.some((m) => m.type === 'done' || m.type === 'final_error')) break;
    if (!timers.size) { await new Promise((x) => setTimeout(x, 10)); continue; }
    const nx = [...timers.values()].sort((a, b) => a.t - b.t || a.id - b.id)[0]; timers.delete(nx.id); vt = Math.max(vt, nx.t); nx.fn();
  }
  const done = msgs.find((m) => m.type === 'done'); if (!done) { console.log('NO DONE', msgs.slice(-2)); process.exit(1); }
  fs.mkdirSync(outdir, { recursive: true });
  const PART = 249000, n = Math.ceil(done.enc.length / PART);
  for (let k = 0; k < n; k++) {
    const part = done.enc.slice(k * PART, (k + 1) * PART), ps = crypto.createHash('sha256').update(part, 'utf8').digest('hex');
    const s = 'MORP1 ' + k + ' ' + n + ' ' + done.gz_bytes + ' ' + done.gz_sha256 + ' ' + done.raw_sha256 + ' ' + ps + ' ' + part.length + '|' + part + (part.length < 90000 ? 'x'.repeat(90000 - part.length) : '');
    fs.writeFileSync(path.join(outdir, 'part' + k + '.txt'), JSON.stringify([{ type: 'text', text: JSON.stringify(s) + '\n(captured at origin selftest)' }]));
  }
  console.log(JSON.stringify({ variant, reads: done.summary.reads, stopped: done.summary.stopped, parts: n }));
})();

// Synthetic self-test for pilot 002 (no network). Runs the frozen worker function under a virtual clock against a mocked
// chain/API built from pilot 001's real response shapes, then writes RAYP2 tool-result-style part files for the decoder.
// usage: node run_selftest.js <variant> <outdir>   variants: normal | missing | budget | rpcerror | http429
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm'), zlib = require('zlib'), crypto = require('crypto');
const variant = process.argv[2] || 'normal', outdir = process.argv[3] || '/tmp/st';
const study = path.resolve(__dirname, '..');
const workerSrc = fs.readFileSync(path.join(study, 'ray_pilot_002_worker.js'), 'utf8');
const E1 = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(study, 'raw', 'ray-pilot-001-raw.json.gz'))));
const L1 = Object.fromEntries(E1.rows.map((r) => [r.label, r]));
const A58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
const b58 = (u8) => { let n = 0n; for (const b of u8) n = (n << 8n) | BigInt(b); let s = ''; while (n > 0n) { s = A58[Number(n % 58n)] + s; n /= 58n; } for (const b of u8) { if (b === 0) s = '1' + s; else break; } return s; };
let seed = 7; const rnd = () => { seed = (seed * 1103515245 + 12345) & 0x7fffffff; return seed; };
const randKey = (n) => b58(Uint8Array.from({ length: n }, () => rnd() & 255).map((x, i) => (i === 0 ? (x | 1) : x)));
const T0 = Date.UTC(2026, 10, 15, 9, 0, 40);
const slotAt = (t) => 470000000 + Math.floor((t - T0) / 400);
const TOK = 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA', T22 = 'TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb';
const RAY = '4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R', USDC = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v';
const PROJ = 'projjosVCPQH49d5em7VYS7fJZzaqKixqKtus7yk416', PROCX = 'ProCXqRcXJjoUd1RNoo28bSizAA6EEqt9wURZYPDc5u', HOLD = 'DdHDoz94o2WJmD9myRobHCwtx1bESpHTd4SSPe6VEZaz';
const CLMM = 'CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', ROUTER = 'routeUGWgWzqBWFcrCfv8tritsqukccJPu3q5GPP3xS';
const ACC = {
  proj_usdc: 'J2qVJJK9CeCVSMQtbUwi8KJiMZfETZUHSawM3E4AgJpS', proj_ray: 'CAVvfNWWPK3E3omyEDkvh55B9YeYAoydiJpagMY7M6KX', hold_ray: 'BEVT2yGq2rvvPCnMipktFWxJaouidExC7scW9GHhMuzi',
  pool_rayusdc: '7DFVkReyQT52W1ocZ6Xuva1QSqa6KeGuk9boGALi9C4H', vault_usdc: '7YfFZkKLSrx5f7rAEGVUX43wm8rUYoWKL1aZbpZKo7Ka', vault_ray: '2ceDmqoxJZYFBBNdbvLh9a6bWEyUXuV8vXwpT69mF8rk',
  pnlcex: 'PNLCEXttgDdmAe7KoPgWDXWWAEHW14yPcGJRTA8BpvF', pnlcex_ray: '9f5e3zw6BNwqXj4je6qbEhDndf9CemEDEPzin8zJVaGL'
};
// collect source pool from pilot 001's panel (USD1/USDC CLMM), decoded from the real account bytes
const gma = JSON.parse(L1.S4_snapshot1_batch1.text).result.value; const gmaKeys = JSON.parse(L1.S4_snapshot1_batch1.body).params[0];
const POOL = 'BCDdHonby65iduz3Ev3c9v5XjNkzyu5e56KRFHpBM4T9'; const pb = Buffer.from(gma[gmaKeys.indexOf(POOL)].data[0], 'base64');
const pkAt = (o) => b58(pb.subarray(o, o + 32));
const CP = { config: pkAt(9), mintA: pkAt(73), mintB: pkAt(105), vaultA: pkAt(137), vaultB: pkAt(169) };
ACC.proj_mintA = randKey(32);
const accInfo = {}; const setAcc = (a, mint, owner) => { accInfo[a] = { mint, owner }; };
setAcc(ACC.proj_usdc, USDC, PROJ); setAcc(ACC.proj_ray, RAY, PROJ); setAcc(ACC.hold_ray, RAY, HOLD); setAcc(ACC.vault_usdc, USDC, ACC.pool_rayusdc);
setAcc(ACC.vault_ray, RAY, ACC.pool_rayusdc); setAcc(ACC.pnlcex_ray, RAY, ACC.pnlcex); setAcc(CP.vaultA, CP.mintA, POOL); setAcc(CP.vaultB, CP.mintB, POOL);
setAcc(ACC.proj_mintA, CP.mintA, PROJ);
const recB = CP.mintB === USDC ? ACC.proj_usdc : randKey(32); if (CP.mintB !== USDC) setAcc(recB, CP.mintB, PROJ);
const ledger = { [ACC.proj_usdc]: 5000000000n, [ACC.proj_ray]: 44649252n, [ACC.hold_ray]: 23497814679036n, [ACC.vault_usdc]: 9000000000000n, [ACC.vault_ray]: 9000000000000n,
  [ACC.pnlcex_ray]: 13878n, [CP.vaultA]: 5000000000000n, [CP.vaultB]: 5000000000000n, [ACC.proj_mintA]: 0n };
if (!(recB in ledger)) ledger[recB] = 0n;
const xfer = (src, dst, amt, auth, sh) => ({ program: 'spl-token', programId: TOK, stackHeight: sh, parsed: { type: 'transferChecked', info: { authority: auth, destination: dst, mint: accInfo[src].mint, source: src, tokenAmount: { amount: String(amt), decimals: 6 } } } });
const raw = (prog, dataHex, accts, sh) => ({ programId: prog, accounts: accts, data: b58(Buffer.from(dataHex, 'hex')), stackHeight: sh });
const TX = [];
function addTx(t, kind, err) {
  const sig = randKey(64), slot = slotAt(t); let top = [], inner = [], keys = [], moves = [];
  if (kind === 'swap') {
    const u = 11000000 + (TX.length % 97), r = 8000000 + (TX.length % 89);
    keys = [PROJ, ACC.proj_usdc, ACC.proj_ray, ACC.pool_rayusdc, ACC.vault_usdc, ACC.vault_ray, ROUTER, CLMM, TOK];
    top = [raw(ROUTER, '00c819a90000000000', [PROJ, ACC.proj_usdc, ACC.proj_ray, ACC.pool_rayusdc], 1), raw('ComputeBudget111111111111111111111111111111', '03ac09020000000000', [], 1)];
    inner = [{ index: 0, instructions: [raw(CLMM, '2b04ed0b1ac91e62c8', [PROJ, ACC.pool_rayusdc], 2), xfer(ACC.proj_usdc, ACC.vault_usdc, u, PROJ, 3), xfer(ACC.vault_ray, ACC.proj_ray, r, ACC.pool_rayusdc, 3)] }];
    moves = [[ACC.proj_usdc, -u], [ACC.vault_usdc, u], [ACC.vault_ray, -r], [ACC.proj_ray, r]];
  } else if (kind === 'collect') {
    const a = 1234567 + TX.length, b = 7654321 + TX.length;
    const accts = [PROJ, POOL, CP.config, CP.vaultA, CP.vaultB, CP.mintA, CP.mintB, ACC.proj_mintA, recB, TOK, T22];
    keys = accts.slice(); keys.push(CLMM);
    const data = '8888fcddc2427e59' + Buffer.from(new BigUint64Array([18446744073709551615n, 18446744073709551615n]).buffer).toString('hex');
    top = [raw(CLMM, data, accts, 1)];
    inner = [{ index: 0, instructions: [xfer(CP.vaultA, ACC.proj_mintA, a, POOL, 2), xfer(CP.vaultB, recB, b, POOL, 2)] }];
    moves = [[CP.vaultA, -a], [ACC.proj_mintA, a], [CP.vaultB, -b], [recB, b]];
  } else if (kind === 'buyback') {
    const a = 300000000; keys = [PROJ, ACC.proj_ray, ACC.hold_ray, TOK];
    top = [xfer(ACC.proj_ray, ACC.hold_ray, a, PROJ, 1)]; moves = [[ACC.proj_ray, -a], [ACC.hold_ray, a]];
  } else if (kind === 'pnlcex') {
    keys = [ACC.pnlcex, ACC.pnlcex_ray, ACC.hold_ray, TOK]; top = [xfer(ACC.pnlcex_ray, ACC.hold_ray, 102, ACC.pnlcex, 1)]; moves = [[ACC.pnlcex_ray, -102], [ACC.hold_ray, 102]];
  } else if (kind === 'cpmmfail') {
    keys = [PROCX, 'CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C']; top = [raw('CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C', '8888fcddc2427e59', [PROCX], 1)]; moves = [];
  }
  TX.push({ sig, t, slot, err: err || null, kind, keys, top, inner, moves });
}
const swapEvery = variant === 'budget' ? 2000 : 8000;
for (let t = T0 - 120000; t < T0 + 960000; t += swapEvery) addTx(t, 'swap');
for (const dt of [200000, 500000]) addTx(T0 + dt, 'collect');
addTx(T0 + 400000, 'buyback'); addTx(T0 + 600000, 'pnlcex');
for (let t = T0 - 30000; t < T0 + 900000; t += 3000) addTx(t, 'cpmmfail', { InstructionError: [0, { Custom: 6001 }] });
TX.sort((a, b) => a.t - b.t || (a.sig < b.sig ? -1 : 1));
const missingSig = variant === 'missing' ? TX.filter((x) => x.kind === 'swap' && x.t > T0 + 300000)[0].sig : null;
for (const x of TX) {
  x.pre = {}; x.post = {};
  for (const a of x.keys) if (accInfo[a]) x.pre[a] = ledger[a];
  if (!x.err) for (const [a, d] of x.moves) ledger[a] += BigInt(d);
  for (const a of x.keys) if (accInfo[a]) x.post[a] = ledger[a];
}
function balanceAt(owner, mint, slot) {
  const out = [];
  for (const a of Object.keys(accInfo)) {
    if (accInfo[a].owner !== owner || accInfo[a].mint !== mint) continue;
    let v = null;
    for (const x of TX) { if (x.slot > slot) break; if (a in x.post) v = x.post[a]; }
    if (v === null) { const first = TX.find((x) => a in x.pre); v = first ? first.pre[a] : 0n; }
    out.push({ pubkey: a, account: { data: { parsed: { info: { isNative: false, mint, owner, state: 'initialized', tokenAmount: { amount: String(v), decimals: 6 } }, type: 'account' }, program: 'spl-token', space: 165 }, executable: false, lamports: 2039280, owner: TOK, rentEpoch: 0, space: 165 } });
  }
  return out;
}
function txJson(x) {
  const keyObjs = x.keys.map((k, i) => ({ pubkey: k, signer: i === 0, writable: true, source: 'transaction' }));
  const tb = (side) => x.keys.map((k, i) => accInfo[k] ? { accountIndex: i, mint: accInfo[k].mint, owner: accInfo[k].owner, programId: TOK, uiTokenAmount: { amount: String(side[k]), decimals: 6 } } : null).filter(Boolean);
  return { blockTime: Math.floor(x.t / 1000), slot: x.slot, version: 0, meta: { err: x.err, fee: 5000, innerInstructions: x.inner, logMessages: [], preTokenBalances: tb(x.pre), postTokenBalances: tb(x.post), status: x.err ? { Err: x.err } : { Ok: null } },
    transaction: { message: { accountKeys: keyObjs, instructions: x.top, recentBlockhash: '11111111111111111111111111111111' }, signatures: [x.sig] } };
}
let vt = T0; const timers = new Map(); let tid = 0; const msgs = []; let rpcCount = 0, sigCalls = 0;
const respond = (status, obj) => ({ status, text: async () => (typeof obj === 'string' ? obj : JSON.stringify(obj)) });
async function mockFetch(url, opts) {
  const curSlot = slotAt(vt);
  if (url.startsWith('https://api-v3.raydium.io/')) {
    if (variant === 'http429') return respond(429, 'Too Many Requests');
    if (!url.includes('sortField=fee24h')) throw new Error('unexpected api url ' + url);
    return respond(200, L1.S2_discovery_list_v2.text);
  }
  if (url.startsWith('https://lite-api.jup.ag/swap/v1/quote')) {
    const q = new URL(url).searchParams; const amt = BigInt(q.get('amount')); const buy = q.get('inputMint') === USDC;
    const out = buy ? amt * 1000n / 1380n : amt * 1370n / 1000n;
    return respond(200, { inputMint: q.get('inputMint'), inAmount: String(amt), outputMint: q.get('outputMint'), outAmount: String(out), priceImpactPct: '0.0012', slippageBps: 50,
      routePlan: [{ swapInfo: { ammKey: ACC.pool_rayusdc, label: 'Raydium CLMM', inputMint: q.get('inputMint'), outputMint: q.get('outputMint'), inAmount: String(amt), outAmount: String(out) }, percent: 100 }], contextSlot: curSlot, timeTaken: 0.01 });
  }
  if (url === 'https://solana-rpc.publicnode.com') {
    rpcCount++;
    const b = JSON.parse(opts.body); const p = b.params;
    if (b.method === 'getTokenAccountsByOwner') return respond(200, { jsonrpc: '2.0', id: 1, result: { context: { apiVersion: '3.0', slot: curSlot }, value: balanceAt(p[0], p[1].mint, curSlot) } });
    if (b.method === 'getMultipleAccounts' && p[1].encoding === 'jsonParsed') {
      return respond(200, { jsonrpc: '2.0', id: 1, result: { context: { slot: curSlot }, value: p[0].map((k) => { const info = accInfo[k]; if (!info) return null; const v = balanceAt(info.owner, info.mint, curSlot).find((x) => x.pubkey === k); return v ? v.account : null; }) } });
    }
    if (b.method === 'getMultipleAccounts') {
      const all = {};
      for (const lab of ['S4_snapshot1_batch0', 'S4_snapshot1_batch1', 'S4_configs_batch0']) { const ks = JSON.parse(L1[lab].body).params[0]; const vs = JSON.parse(L1[lab].text).result.value; ks.forEach((k, i) => { all[k] = vs[i]; }); }
      return respond(200, { jsonrpc: '2.0', id: 1, result: { context: { slot: curSlot }, value: p[0].map((k) => all[k] || null) } });
    }
    if (b.method === 'getSignaturesForAddress') {
      sigCalls++;
      if (variant === 'rpcerror' && sigCalls === 3) return respond(200, { jsonrpc: '2.0', id: 1, error: { code: -32016, message: 'Minimum context slot has not been reached' } });
      let list = TX.filter((x) => x.slot <= curSlot && x.keys.includes(p[0]) && x.sig !== missingSig).sort((a, b) => b.slot - a.slot || (a.sig < b.sig ? 1 : -1));
      if (p[1].before) { const i = list.findIndex((x) => x.sig === p[1].before); list = list.slice(i + 1); }
      list = list.slice(0, p[1].limit);
      return respond(200, { jsonrpc: '2.0', id: 1, result: list.map((x) => ({ blockTime: Math.floor(x.t / 1000), confirmationStatus: 'confirmed', err: x.err, memo: null, signature: x.sig, slot: x.slot })) });
    }
    if (b.method === 'getTransaction') { const x = TX.find((y) => y.sig === p[0]); return respond(200, { jsonrpc: '2.0', id: 1, result: x ? txJson(x) : null }); }
    throw new Error('unexpected rpc ' + b.method);
  }
  throw new Error('unexpected url ' + url);
}
class VDate extends Date { constructor(...a) { if (a.length) super(...a); else super(vt); } static now() { return vt; } }
const ctx = { console, TextEncoder, TextDecoder, crypto: globalThis.crypto, CompressionStream, Response, Blob, AbortController, URL, atob, btoa, Date: VDate,
  setTimeout: (fn, ms) => { const id = ++tid; timers.set(id, { t: vt + Math.max(0, ms || 0), fn, id }); return id; }, clearTimeout: (id) => { timers.delete(id); },
  postMessage: (m) => { msgs.push(m); }, fetch: (u, o) => mockFetch(u, o) };
ctx.self = ctx; vm.createContext(ctx);
vm.runInContext('(' + workerSrc + ')()', ctx);
(async () => {
  ctx.self.onmessage({ data: { cmd: 'start', worker_sha256: 'selftest', launcher_sha256: 'selftest', lst_instance: 'selftest' } });
  for (let guard = 0; guard < 2000000; guard++) {
    for (let k = 0; k < 20; k++) await new Promise((r) => setImmediate(r));
    if (msgs.some((m) => m.type === 'done' || m.type === 'final_error')) break;
    if (!timers.size) { await new Promise((r) => setTimeout(r, 20)); continue; }
    const next = [...timers.values()].sort((a, b) => a.t - b.t || a.id - b.id)[0]; timers.delete(next.id); vt = Math.max(vt, next.t); next.fn();
  }
  const done = msgs.find((m) => m.type === 'done'); if (!done) { console.log('NO DONE', msgs.slice(-3)); process.exit(1); }
  fs.mkdirSync(outdir, { recursive: true });
  const PART = 249000, n = Math.ceil(done.enc.length / PART), files = [];
  for (let k = 0; k < n; k++) {
    const part = done.enc.slice(k * PART, (k + 1) * PART); const ps = crypto.createHash('sha256').update(part, 'utf8').digest('hex');
    const pad = part.length < 90000 ? '一'.repeat(90000 - part.length) : '';
    const s = 'RAYP2 ' + k + ' ' + n + ' ' + done.gz_bytes + ' ' + done.gz_sha256 + ' ' + done.raw_sha256 + ' ' + ps + ' ' + part.length + '\n' + part + pad;
    const f = path.join(outdir, 'part' + k + '.txt'); fs.writeFileSync(f, JSON.stringify([{ type: 'text', text: JSON.stringify(s) + '\n(captured at origin selftest)' }])); files.push(f);
  }
  const prog = msgs.filter((m) => m.type === 'progress');
  console.log(JSON.stringify({ variant, summary: done.summary, parts: files, progress_msgs: prog.length, virtual_minutes: (vt - T0) / 60000, tx_total: TX.length, collect_pool: POOL, collect_mints: [CP.mintA, CP.mintB] }));
})();

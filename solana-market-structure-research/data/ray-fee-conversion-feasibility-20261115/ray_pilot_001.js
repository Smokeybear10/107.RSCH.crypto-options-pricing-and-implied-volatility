// RAY feasibility pilot 001 — browser steps (built-in browser tab main thread; short foreground calls only).
// Caps: <= 20 requests, <= 5 min from first request, <= 10 MB received; stop (no retry) on HTTP 429, any non-200 or RPC error.
(() => {
  const W = window;
  if (W.__raypilot001) return 'REFUSED: pilot state already exists';
  const RPC = 'https://solana-rpc.publicnode.com';
  const API = 'https://api-v3.raydium.io';
  const CLMM = 'CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', CPMM = 'CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C';
  const WALLETS = { clmm_collection: 'projjosVCPQH49d5em7VYS7fJZzaqKixqKtus7yk416', cpmm_collection: 'ProCXqRcXJjoUd1RNoo28bSizAA6EEqt9wURZYPDc5u', ray_buyback_holding: 'DdHDoz94o2WJmD9myRobHCwtx1bESpHTd4SSPe6VEZaz' };
  const ALPH = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
  const b58 = (u8) => { let n = 0n; for (const b of u8) n = (n << 8n) | BigInt(b); let s = ''; while (n > 0n) { s = ALPH[Number(n % 58n)] + s; n /= 58n; } for (const b of u8) { if (b === 0) s = '1' + s; else break; } return s; };
  const b64u8 = (s) => { const bin = atob(s); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; };
  const S = { first_ms: null, raw: [], requests: 0, bytes: 0, stopped: null, selection: null, configs: null };
  async function rec(label, url, body) {
    if (S.stopped) throw new Error('stopped: ' + S.stopped);
    if (S.requests >= 20) { S.stopped = 'REQUEST_CAP'; throw new Error(S.stopped); }
    if (S.first_ms !== null && Date.now() - S.first_ms > 300000) { S.stopped = 'WALL_CAP'; throw new Error(S.stopped); }
    if (S.first_ms === null) S.first_ms = Date.now();
    S.requests++;
    const send = Date.now(); let status = -1, text = '', err = null;
    try {
      const r = await fetch(url, body ? { method: 'POST', headers: { 'content-type': 'application/json' }, body } : {});
      status = r.status; text = await r.text();
    } catch (e) { err = String(e).slice(0, 300); }
    const row = { label, url, body: body || null, send_ms: send, recv_ms: Date.now(), status, err, bytes: text.length, text };
    S.raw.push(row); S.bytes += text.length;
    let rpcErr = false; if (body) { try { rpcErr = !!JSON.parse(text).error; } catch (e) { rpcErr = true; } }
    if (status === 429) S.stopped = 'HTTP_429';
    else if (status !== 200 || err) S.stopped = 'HTTP_ERROR ' + status;
    else if (rpcErr) S.stopped = 'RPC_ERROR';
    else if (S.bytes > 10e6) S.stopped = 'BYTE_CAP';
    return row;
  }
  const rpc = (label, method, params) => rec(label, RPC, JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }));
  async function step1() {
    const v = await rec('S1_access_version', API + '/main/version');
    if (S.stopped) return { stop: S.stopped, gate: 'G1' };
    let vj = null; try { vj = JSON.parse(v.text); } catch (e) { S.stopped = 'G1_UNREADABLE'; return { stop: S.stopped }; }
    const d = await rec('S2_discovery_list_v2', API + '/pools/info/list-v2?size=100&hasReward=false&sortField=liquidity&sortType=desc');
    if (S.stopped) return { stop: S.stopped, gate: 'G2' };
    const j = JSON.parse(d.text);
    const list = Array.isArray(j.data) ? j.data : (j.data && Array.isArray(j.data.data) ? j.data.data : []);
    const sel = list.filter(x => x && (x.programId === CLMM || x.programId === CPMM)).slice(0, 20).map(x => ({ id: x.id, programId: x.programId }));
    S.selection = sel;
    return { version_success: vj && vj.success, list_len: list.length, selected: sel.length, clmm: sel.filter(x => x.programId === CLMM).length, cpmm: sel.filter(x => x.programId === CPMM).length, requests: S.requests, bytes: S.bytes };
  }
  async function snapshot(k) {
    const ids = S.selection.map(x => x.id); const out = [];
    for (let i = 0; i < ids.length; i += 10) {
      const r = await rpc('S4_snapshot' + k + '_batch' + (i / 10), 'getMultipleAccounts', [ids.slice(i, i + 10), { encoding: 'base64', commitment: 'confirmed' }]);
      out.push(r); if (S.stopped) return { stop: S.stopped };
    }
    if (k === 1) {
      const cfg = [];
      for (const r of out) {
        const vals = JSON.parse(r.text).result.value;
        for (const a of vals) {
          if (!a) continue;
          const u = b64u8(a.data[0]); const off = a.owner === CLMM ? 9 : 8;
          const c = b58(u.slice(off, off + 32)); if (!cfg.includes(c)) cfg.push(c);
        }
      }
      S.configs = cfg.slice(0, 20);
      for (let i = 0; i < S.configs.length; i += 10) {
        await rpc('S4_configs_batch' + (i / 10), 'getMultipleAccounts', [S.configs.slice(i, i + 10), { encoding: 'base64', commitment: 'confirmed' }]);
        if (S.stopped) return { stop: S.stopped };
      }
    }
    return { snapshot: k, slots: out.map(r => JSON.parse(r.text).result.context.slot), configs: S.configs ? S.configs.length : null, requests: S.requests, bytes: S.bytes, elapsed_s: Math.round((Date.now() - S.first_ms) / 1000) };
  }
  async function txEvidence() {
    const picked = {};
    for (const [name, addr] of Object.entries(WALLETS)) {
      const r = await rpc('S5_signatures_' + name, 'getSignaturesForAddress', [addr, { limit: 10, commitment: 'confirmed' }]);
      if (S.stopped) return { stop: S.stopped };
      const sig = (JSON.parse(r.text).result || []).find(x => x.err === null);
      picked[name] = sig ? sig.signature : null;
    }
    for (const [name, sig] of Object.entries(picked)) {
      if (!sig) continue;
      await rpc('S5_transaction_' + name, 'getTransaction', [sig, { encoding: 'jsonParsed', maxSupportedTransactionVersion: 0, commitment: 'confirmed' }]);
      if (S.stopped) return { stop: S.stopped };
    }
    return { picked: Object.fromEntries(Object.entries(picked).map(([k, v]) => [k, !!v])), requests: S.requests, bytes: S.bytes, elapsed_s: Math.round((Date.now() - S.first_ms) / 1000) };
  }
  async function exportRaw() {
    const enc = new TextEncoder().encode(JSON.stringify({ rows: S.raw, selection: S.selection, configs: S.configs, stopped: S.stopped, requests: S.requests, bytes: S.bytes }));
    const gz = new Uint8Array(await new Response(new Blob([enc]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer());
    const hx = (b) => Array.from(new Uint8Array(b)).map(x => x.toString(16).padStart(2, '0')).join('');
    const o = []; let acc = 0, bits = 0;
    for (let i = 0; i < gz.length; i++) { acc = (acc << 8) | gz[i]; bits += 8; while (bits >= 14) { bits -= 14; o.push(0x4E00 + ((acc >> bits) & 0x3FFF)); } acc &= (1 << bits) - 1; }
    if (bits > 0) o.push(0x4E00 + ((acc << (14 - bits)) & 0x3FFF));
    let body = ''; for (let i = 0; i < o.length; i += 8192) body += String.fromCharCode.apply(null, o.slice(i, i + 8192));
    const pad = body.length < 90000 ? '一'.repeat(90000 - body.length) : '';
    return `RAYP1 ${gz.length} ${hx(await crypto.subtle.digest('SHA-256', gz))} ${hx(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(body)))}\n${body}${pad}`;
  }
  W.__raypilot001 = { S, step1, snapshot, txEvidence, exportRaw };
  return 'ray pilot 001 loaded';
})()

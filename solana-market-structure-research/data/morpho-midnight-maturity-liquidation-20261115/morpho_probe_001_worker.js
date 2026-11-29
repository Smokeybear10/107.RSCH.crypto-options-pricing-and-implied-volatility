function MORPW() {
  'use strict';
  // Morpho Midnight probe 001 worker (Base). Public anonymous GET/POST reads only. No keys, no wallet, no signing.
  const P = {
    api: 'https://api.morpho.org/v0/midnight', rpc: 'https://mainnet.base.org', chain_id: 8453,
    midnight: '0xAdedD8ab6dE832766Fedf0FaC4992E5C4D3EA18A', usdc: '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913',
    weth: '0x4200000000000000000000000000000000000006', zero: '0x0000000000000000000000000000000000000000',
    t_sample: 1794733920, max_markets: 10, max_reads: 25, max_bytes: 2097152, max_wall_ms: 300000, gap_ms: 1010, fetch_timeout_ms: 20000,
    sel: { debt: '0x93af51c2', collateral: '0xecdcc72d', decimals: '0x313ce567', price: '0xa035b1fe' }
  };
  const S = { started: false, t0: null, reads: 0, bytes: 0, stopped: null, stage: 'init', rows: [], lastStart: 0, hashes: null, marks: {},
    selected: [], discovery_cursor: null, positions: {}, truncated: [], focus: null, focus_market: null, block: null, final: null };
  const now = () => Date.now();
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const enc = new TextEncoder();
  const hex = (b) => Array.from(new Uint8Array(b)).map((x) => x.toString(16).padStart(2, '0')).join('');
  const lc = (s) => String(s || '').toLowerCase();
  const pad = (h) => String(h).replace(/^0x/, '').toLowerCase().padStart(64, '0');
  const isId = (s) => /^0x[0-9a-fA-F]{64}$/.test(String(s));
  const isAddr = (s) => /^0x[0-9a-fA-F]{40}$/.test(String(s));
  const prog = () => ({ type: 'progress', stage: S.stage, reads: S.reads, bytes: S.bytes, stopped: S.stopped, t0: S.t0, now: now(),
    elapsed_s: S.t0 === null ? 0 : Math.round((now() - S.t0) / 1000), selected: S.selected.length, focus: !!S.focus });

  async function req(label, kind, url, body) {
    if (S.stopped) return null;
    if (S.reads >= P.max_reads) { S.stopped = 'REQUEST_CAP'; return null; }
    const wait = Math.max(0, S.lastStart + P.gap_ms - now());
    if (S.t0 !== null && now() + wait - S.t0 > P.max_wall_ms) { S.stopped = 'WALL_CAP'; return null; }
    if (wait > 0) await sleep(wait);
    const send = now();
    if (S.t0 === null) S.t0 = send;
    S.reads++; S.lastStart = send;
    let status = -1, text = '', err = null, hdr = null;
    const ctl = new AbortController(); const to = setTimeout(() => ctl.abort(), P.fetch_timeout_ms);
    try {
      const r = await fetch(url, body ? { method: 'POST', headers: { 'content-type': 'application/json' }, body, signal: ctl.signal } : { signal: ctl.signal });
      status = r.status; hdr = { 'cache-control': r.headers.get('cache-control'), 'content-type': r.headers.get('content-type') }; text = await r.text();
    } catch (e) { err = String((e && e.message) || e).slice(0, 300); }
    clearTimeout(to);
    const recv = now(), nb = enc.encode(text).length;
    S.bytes += nb;
    S.rows.push({ i: S.rows.length, stage: S.stage, label, kind, url, body: body || null, send_ms: send, recv_ms: recv, status, err, headers: hdr, bytes: nb, text });
    let j = null, ok = false;
    if (status === 429) S.stopped = 'HTTP_429';
    else if (err) S.stopped = 'FETCH_ERROR';
    else if (status !== 200) S.stopped = 'HTTP_' + status;
    else { try { j = JSON.parse(text); ok = true; } catch (e) { S.stopped = 'UNPARSEABLE'; } }
    if (ok && kind === 'rpc' && (!j || typeof j !== 'object' || j.error !== undefined || !('result' in j))) { ok = false; S.stopped = 'RPC_ERROR'; }
    if (ok && kind === 'api' && (!j || typeof j !== 'object' || j.error !== undefined || !('data' in j))) { ok = false; S.stopped = 'API_SHAPE'; }
    if (!S.stopped && S.bytes > P.max_bytes) S.stopped = 'BYTE_CAP';
    if (!S.stopped && recv - S.t0 > P.max_wall_ms) S.stopped = 'WALL_CAP';
    postMessage(prog());
    return ok ? j : null;
  }
  const api = (label, path) => req(label, 'api', P.api + path, null);
  const rpc = (label, method, params) => req(label, 'rpc', P.rpc, JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }));

  async function discovery() {
    S.stage = 'S1';
    const j = await api('S1_discovery', '/markets?chain_ids=8453&loan_assets=' + P.usdc + '&collateral_assets=' + P.weth + '&liquidator_gates=' + P.zero
      + '&maturity_lte=' + (P.t_sample - 1) + '&sort_by=maturity&sort_direction=desc&limit=10');
    if (!j) return;
    S.discovery_cursor = j.cursor === undefined ? null : j.cursor;
    const list = Array.isArray(j.data) ? j.data : [];
    S.selected = list.filter((m) => m && isId(m.market_id) && m.chain_id === P.chain_id && lc(m.loan_token) === lc(P.usdc) && Array.isArray(m.collaterals)
      && m.collaterals.length === 1 && lc(m.collaterals[0].token) === lc(P.weth) && lc(m.liquidator_gate) === P.zero
      && typeof m.maturity === 'number' && m.maturity < P.t_sample)
      .slice(0, P.max_markets).map((m) => ({ market_id: m.market_id, maturity: m.maturity, oracle: m.collaterals[0].oracle }));
  }

  async function positions() {
    S.stage = 'S2';
    const all = [];
    for (let k = 0; k < S.selected.length; k++) {
      const m = S.selected[k];
      const j = await api('S2_positions_' + k, '/markets/' + m.market_id + '/positions?types=borrow&debt_gte=1&sort_by=debt&sort_direction=desc&limit=100');
      if (!j) return;
      const data = Array.isArray(j.data) ? j.data : [];
      S.positions[m.market_id] = { n: data.length, cursor: j.cursor === undefined ? null : j.cursor };
      if (S.positions[m.market_id].cursor !== null) S.truncated.push(m.market_id);
      for (const p of data) if (p && /^[0-9]+$/.test(String(p.debt)) && BigInt(String(p.debt)) >= 1n && isAddr(p.user_address)) all.push({ k, market_id: m.market_id, user: p.user_address, debt: String(p.debt) });
    }
    all.sort((a, b) => { const da = BigInt(a.debt), db = BigInt(b.debt); if (da !== db) return da > db ? -1 : 1; if (a.k !== b.k) return a.k - b.k; return lc(a.user) < lc(b.user) ? -1 : (lc(a.user) > lc(b.user) ? 1 : 0); });
    S.focus = all.length ? all[0] : null;
    S.focus_market = S.focus ? S.selected[S.focus.k] : (S.selected[0] || null);
  }

  async function focusApi() {
    if (!S.focus_market) return;
    const id = S.focus_market.market_id;
    S.stage = 'S3';
    if (!(await api('S3_state', '/markets/' + id + '/state'))) return;
    S.stage = 'S4';
    if (!(await api('S4_tx_full_liquidation', '/markets/' + id + '/transactions?event_types=full_liquidation&limit=100'))) return;
    await api('S4_tx_partial_liquidation', '/markets/' + id + '/transactions?event_types=partial_liquidation&limit=100');
  }

  async function chain() {
    S.stage = 'S5';
    if (!(await rpc('S5_chain_id', 'eth_chainId', []))) return;
    const b = await rpc('S5_block', 'eth_getBlockByNumber', ['latest', false]);
    if (!b) return;
    const B = b.result && b.result.number;
    if (!/^0x[0-9a-fA-F]+$/.test(String(B))) { S.stopped = 'NO_BLOCK_NUMBER'; return; }
    S.block = B;
    if (!(await rpc('S5_code_midnight', 'eth_getCode', [P.midnight, B]))) return;
    if (S.focus_market && !(await rpc('S5_code_market', 'eth_getCode', ['0x' + S.focus_market.market_id.slice(-40), B]))) return;
    if (!(await rpc('S5_decimals_usdc', 'eth_call', [{ to: P.usdc, data: P.sel.decimals }, B]))) return;
    if (!(await rpc('S5_decimals_weth', 'eth_call', [{ to: P.weth, data: P.sel.decimals }, B]))) return;
    if (S.focus_market && isAddr(S.focus_market.oracle) && !(await rpc('S5_oracle_price', 'eth_call', [{ to: S.focus_market.oracle, data: P.sel.price }, B]))) return;
    if (!(await rpc('S5_gas_price', 'eth_gasPrice', []))) return;
    if (S.focus) {
      const id = pad(S.focus.market_id), u = pad(S.focus.user);
      if (!(await rpc('S5_debt_focus', 'eth_call', [{ to: P.midnight, data: P.sel.debt + id + u }, B]))) return;
      await rpc('S5_collateral_focus', 'eth_call', [{ to: P.midnight, data: P.sel.collateral + id + u + pad('0x0') }, B]);
    }
  }

  async function finalize() {
    S.stage = 'FINAL';
    const doc = { protocol: 'morpho-midnight-probe-001', hashes: S.hashes, cfg: P, t0_ms: S.t0, end_ms: now(), reads: S.reads, bytes: S.bytes, stopped: S.stopped,
      marks: S.marks, selected: S.selected, discovery_cursor: S.discovery_cursor, positions: S.positions, truncated: S.truncated, focus: S.focus,
      focus_market: S.focus_market, block: S.block, rows: S.rows };
    const raw = enc.encode(JSON.stringify(doc));
    const rawSha = hex(await crypto.subtle.digest('SHA-256', raw));
    const gz = new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer());
    const gzSha = hex(await crypto.subtle.digest('SHA-256', gz));
    const o = new Uint16Array(Math.ceil(gz.length * 8 / 14)); let acc = 0, bits = 0, n = 0;
    for (let i = 0; i < gz.length; i++) { acc = (acc << 8) | gz[i]; bits += 8; while (bits >= 14) { bits -= 14; o[n++] = 0x4E00 + ((acc >> bits) & 0x3FFF); } acc &= (1 << bits) - 1; }
    if (bits > 0) o[n++] = 0x4E00 + ((acc << (14 - bits)) & 0x3FFF);
    let body = ''; for (let i = 0; i < n; i += 8192) body += String.fromCharCode.apply(null, o.subarray(i, Math.min(n, i + 8192)));
    const summary = Object.assign(prog(), { done: true, raw_bytes: raw.length, raw_sha256: rawSha, gz_bytes: gz.length, gz_sha256: gzSha, enc_chars: body.length });
    S.final = { type: 'done', summary, enc: body, gz_bytes: gz.length, gz_sha256: gzSha, raw_sha256: rawSha };
    postMessage(S.final);
  }

  async function run(m) {
    S.hashes = { worker_sha256: m.worker_sha256 || null, launcher_sha256: m.launcher_sha256 || null, lst_instance: m.lst_instance || null };
    try {
      await discovery();
      if (!S.stopped) await positions();
      if (!S.stopped) await focusApi();
      if (!S.stopped) await chain();
    } catch (e) { S.stopped = S.stopped || ('EXCEPTION ' + String((e && e.message) || e).slice(0, 200)); }
    S.marks.end_ms = now();
    try { await finalize(); } catch (e) { postMessage({ type: 'final_error', error: String((e && e.message) || e).slice(0, 300) }); }
  }

  self.onmessage = (e) => {
    const m = (e && e.data) || {};
    if (m.cmd === 'start') { if (S.started) { postMessage({ type: 'refused', reason: 'already started' }); return; } S.started = true; run(m); }
    else if (m.cmd === 'status') postMessage(prog());
    else if (m.cmd === 'resend' && S.final) postMessage(S.final);
  };
}
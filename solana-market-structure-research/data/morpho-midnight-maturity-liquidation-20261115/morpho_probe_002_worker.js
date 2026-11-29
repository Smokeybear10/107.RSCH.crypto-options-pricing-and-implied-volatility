function MORPW2() {
  'use strict';
  // Morpho Midnight probe 002 worker (Base). Public anonymous GET/POST reads only. No keys, no wallet, no signing, no broadcast.
  const ZERO = '0x0000000000000000000000000000000000000000';
  const LCOL = [
    { token: '0x4200000000000000000000000000000000000006', lltv: '860000000000000000', cursor: '300000000000000000', oracle: '0xFEa2D58cEfCb9fcb597723c6bAE66fFE4193aFE4' },
    { token: '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913', lltv: '980000000000000000', cursor: '300000000000000000', oracle: '0x4429112b3C00b40Cf295db81cfcdE39d7d5ADC1d' }];
  const P = {
    api: 'https://api.morpho.org/v0/midnight', rpc: 'https://mainnet.base.org', chain_id: 8453, chain_hex: '0x2105',
    midnight: '0xAdedD8ab6dE832766Fedf0FaC4992E5C4D3EA18A', usdc: '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913',
    weth: '0x4200000000000000000000000000000000000006', zero: ZERO,
    factory: '0x33128a8fC17869897dcE68Ed026d694621f6FDfD', quoter: '0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a',
    gpo: '0x420000000000000000000000000000000000000F',
    listed: [
      { market_id: '0x24c79f39854ce0e9c6030006459a86ce00f1d32f3820254e67c27b08212234db', maturity: 1793372400 },
      { market_id: '0xbaee1733b9287b3b25e94f792d23097ae3b54f15d01dfbe8ee47fd5e9a4a9f83', maturity: 1790780400 },
      { market_id: '0x5fa5df81fc38dc1b8970cfdb5125c9e9b84a7e5f75ce25dbdfc1ab98ef009730', maturity: 1790694000 }],
    t_sample: 1794762000, window_s: 2592000, min_debt: '100000000', max_upcoming: 10, max_spot: 3,
    max_reads: 40, max_bytes: 3145728, max_wall_ms: 480000, gap_ms: 1010, fetch_timeout_ms: 20000,
    pass1_max_reads: 24, pass2_max_reads: 20, state_post_max_reads: 25, quote_reserve: 8,
    tiers: [500, 3000, 100, 10000], capitals: ['10000000000', '1000000000'], l1_tx_size: 1000, op_gas_default: 1000000,
    tx: '0x173440c1574f21d0b133c2f11d26179c0e0660a2901d1366aebbe7c71b472a0b',
    sel: { debt: '0x93af51c2', collateral: '0xecdcc72d', price: '0xa035b1fe', getPool: '0x1698ee82', quote: '0xc6a5026a', l1ub: '0xf1c7a58b', opfee: '0x275aedd2' }
  };
  const S = { started: false, t0: null, reads: 0, bytes: 0, stopped: null, stage: 'init', rows: [], lastStart: 0, hashes: null, marks: {},
    discovery_cursor: null, discovery_items: 0, upcoming: [], census: [], skips: [], block: null, block_ts: null, spot: [], oracle_prices: {},
    code_read: {}, quote_target: null, quote_status: 'NOT_REACHED', pools: {}, quote_plan: [], quotes: [], receipt_gas: null, op_gas: null, final: null };
  const SEEN = {};
  const now = () => Date.now();
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const enc = new TextEncoder();
  const hex = (b) => Array.from(new Uint8Array(b)).map((x) => x.toString(16).padStart(2, '0')).join('');
  const lc = (s) => String(s || '').toLowerCase();
  const pad = (h) => String(h).replace(/^0x/, '').toLowerCase().padStart(64, '0');
  const isId = (s) => /^0x[0-9a-fA-F]{64}$/.test(String(s));
  const isAddr = (s) => /^0x[0-9a-fA-F]{40}$/.test(String(s));
  const isDec = (s) => /^[0-9]{1,78}$/.test(String(s));
  const isHex = (s) => /^0x[0-9a-fA-F]+$/.test(String(s));
  const word = (j) => (j && typeof j.result === 'string' && /^0x[0-9a-fA-F]*$/.test(j.result)) ? j.result : null;
  const w0 = (r) => (r && r.length >= 66) ? BigInt('0x' + r.slice(2, 66)) : null;
  const prog = () => ({ type: 'progress', stage: S.stage, reads: S.reads, bytes: S.bytes, stopped: S.stopped, t0: S.t0, now: now(),
    elapsed_s: S.t0 === null ? 0 : Math.round((now() - S.t0) / 1000), census_markets: S.census.length, spot: S.spot.length, quotes: S.quotes.length });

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
      status = r.status; hdr = { 'cache-control': r.headers.get('cache-control'), 'content-type': r.headers.get('content-type'), age: r.headers.get('age') }; text = await r.text();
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
  const call = (label, to, data) => rpc(label, 'eth_call', [{ to, data }, S.block]);
  const posPath = (id, cursor) => '/markets/' + id + '/positions?types=borrow&debt_gte=1&sort_by=debt&sort_direction=desc&limit=100'
    + (cursor ? '&cursor=' + encodeURIComponent(cursor) : '');

  function qualU(m) {
    if (!m || !isId(m.market_id) || m.chain_id !== P.chain_id || lc(m.loan_token) !== lc(P.usdc) || lc(m.liquidator_gate) !== lc(P.zero)) return false;
    if (typeof m.maturity !== 'number' || m.maturity < P.t_sample || !Array.isArray(m.collaterals) || !m.collaterals.length) return false;
    let hasW = false;
    for (const c of m.collaterals) { const t = lc(c && c.token); if (t === lc(P.weth)) hasW = true; else if (t !== lc(P.usdc)) return false; }
    return hasW;
  }

  function record(M, j) {
    const data = Array.isArray(j.data) ? j.data : [];
    M.pages++; M.cursor = (j.cursor === undefined || j.cursor === null || j.cursor === '') ? null : String(j.cursor);
    const seen = SEEN[M.k] || (SEEN[M.k] = {});
    for (const p of data) {
      if (!p || !isAddr(p.user_address) || !isDec(p.debt)) { M.invalid++; continue; }
      const u = lc(p.user_address);
      if (seen[u]) { M.dups++; continue; }
      seen[u] = true;
      M.items.push({ user: p.user_address, debt: String(p.debt),
        collaterals: Array.isArray(p.collaterals) ? p.collaterals.map((c) => ({ token: c && c.token, amount: c && c.amount !== undefined ? String(c.amount) : null })) : [] });
    }
    const last = data.length ? data[data.length - 1] : null;
    M.last_debt = last && isDec(last.debt) ? String(last.debt) : null;
  }

  async function apiPhase() {
    S.stage = 'A1';
    if (!(await api('A1_state_pre', '/markets/' + P.listed[0].market_id + '/state'))) return;
    S.stage = 'A2';
    const d = await api('A2_discovery', '/markets?chain_ids=8453&loan_assets=' + P.usdc + '&collateral_assets=' + P.weth + '&liquidator_gates=' + P.zero
      + '&maturity_gte=' + P.t_sample + '&sort_by=maturity&sort_direction=asc&limit=10');
    if (!d) return;
    S.discovery_cursor = (d.cursor === undefined || d.cursor === null) ? null : String(d.cursor);
    const items = Array.isArray(d.data) ? d.data : [];
    S.discovery_items = items.length;
    S.upcoming = items.filter(qualU).map((m) => ({ market_id: m.market_id, maturity: m.maturity, listed: m.listed === true, enter_gate: m.enter_gate || null,
      collaterals: m.collaterals.map((c) => ({ token: c.token, lltv: String(c.lltv), cursor: String(c.liquidation_cursor), oracle: c.oracle })) }))
      .sort((a, b) => (a.maturity - b.maturity) || (lc(a.market_id) < lc(b.market_id) ? -1 : (lc(a.market_id) > lc(b.market_id) ? 1 : 0)))
      .slice(0, P.max_upcoming);
    const base = (g, m, k) => ({ k, group: g, market_id: m.market_id, maturity: m.maturity, collaterals: m.collaterals, pages: 0, cursor: null,
      items: [], last_debt: null, invalid: 0, dups: 0 });
    P.listed.forEach((m) => S.census.push(base('L', { market_id: m.market_id, maturity: m.maturity, collaterals: LCOL }, S.census.length)));
    S.upcoming.forEach((m) => S.census.push(base('U', m, S.census.length)));
    S.stage = 'A3';
    for (const M of S.census) {
      const j = await api('A3_pos_' + M.k + '_p0', posPath(M.market_id, null));
      if (!j) return;
      record(M, j);
    }
    S.stage = 'A4';
    outer1: for (const M of S.census) {
      while (M.cursor && M.last_debt !== null && BigInt(M.last_debt) >= BigInt(P.min_debt)) {
        if (S.reads + 1 > P.pass1_max_reads) { S.skips.push('A4_budget_at_market_' + M.k); break outer1; }
        const j = await api('A4_pos_' + M.k + '_p' + M.pages, posPath(M.market_id, M.cursor));
        if (!j) return;
        record(M, j);
      }
    }
    S.stage = 'A5';
    outer2: for (const M of S.census) {
      while (M.cursor) {
        if (S.reads + 1 > P.pass2_max_reads) { S.skips.push('A5_budget_at_market_' + M.k); break outer2; }
        const j = await api('A5_pos_' + M.k + '_p' + M.pages, posPath(M.market_id, M.cursor));
        if (!j) return;
        record(M, j);
      }
    }
    S.stage = 'A6';
    if (S.reads + 1 <= P.state_post_max_reads) {
      if (!(await api('A6_state_post', '/markets/' + P.listed[0].market_id + '/state'))) return;
    } else S.skips.push('A6_budget');
  }

  async function rpcPhase() {
    S.stage = 'R1';
    const c = await rpc('R1_chain_id', 'eth_chainId', []);
    if (!c) return;
    if (c.result !== P.chain_hex) { S.stopped = 'CHAIN_MISMATCH'; return; }
    S.stage = 'R2';
    const b = await rpc('R2_block', 'eth_getBlockByNumber', ['latest', false]);
    if (!b) return;
    const B = b.result && b.result.number;
    if (!isHex(B)) { S.stopped = 'NO_BLOCK_NUMBER'; return; }
    S.block = B; S.block_ts = (b.result && b.result.timestamp) || null;
    const all = [];
    S.census.forEach((M) => M.items.forEach((it) => { if (BigInt(it.debt) >= BigInt(P.min_debt)) all.push({ k: M.k, user: it.user, debt: it.debt }); }));
    all.sort((x, y) => {
      const dx = BigInt(x.debt), dy = BigInt(y.debt);
      if (dx !== dy) return dx > dy ? -1 : 1;
      if (x.k !== y.k) return x.k - y.k;
      return lc(x.user) < lc(y.user) ? -1 : (lc(x.user) > lc(y.user) ? 1 : 0);
    });
    S.spot_candidates = all.length;
    const picks = all.slice(0, P.max_spot);
    S.stage = 'R3';
    for (let s = 0; s < picks.length; s++) {
      const sp = picks[s], M = S.census[sp.k], n = M.collaterals.length;
      const needCode = !S.code_read[lc(M.market_id)];
      const maxCost = 1 + n + (needCode ? 1 : 0) + n;
      if (s > 0 && S.reads + maxCost + P.quote_reserve > P.max_reads) { S.skips.push('R3_spot_' + s + '_budget'); break; }
      const id = pad(M.market_id), u = pad(sp.user);
      const rec = { rank: s, k: sp.k, market_id: M.market_id, user: sp.user, api_debt: sp.debt, onchain_debt: null, onchain_collateral: [] };
      S.spot.push(rec);
      const dj = await call('R3_s' + s + '_debt', P.midnight, P.sel.debt + id + u);
      if (!dj) return;
      const dv = w0(word(dj)); rec.onchain_debt = dv === null ? null : dv.toString();
      for (let i = 0; i < n; i++) {
        const cj = await call('R3_s' + s + '_col' + i, P.midnight, P.sel.collateral + id + u + pad('0x' + i.toString(16)));
        if (!cj) return;
        const cv = w0(word(cj)); rec.onchain_collateral.push(cv === null ? null : cv.toString());
      }
      if (needCode) {
        S.code_read[lc(M.market_id)] = true;
        if (!(await rpc('R3_s' + s + '_code', 'eth_getCode', ['0x' + M.market_id.slice(-40), S.block]))) return;
      }
      for (let i = 0; i < n; i++) {
        const amt = rec.onchain_collateral[i], o = M.collaterals[i].oracle;
        if (amt !== null && BigInt(amt) > 0n && isAddr(o) && S.oracle_prices[lc(o)] === undefined) {
          const pj = await call('R3_s' + s + '_price' + i, o, P.sel.price);
          if (!pj) return;
          const pv = w0(word(pj)); S.oracle_prices[lc(o)] = pv === null ? null : pv.toString();
        }
      }
    }
    S.stage = 'R4';
    let Q = null;
    for (const rec of S.spot) {
      const M = S.census[rec.k], wi = M.collaterals.findIndex((x) => lc(x.token) === lc(P.weth));
      if (wi < 0 || rec.onchain_collateral.length <= wi) continue;
      const amt = rec.onchain_collateral[wi], pr = S.oracle_prices[lc(M.collaterals[wi].oracle)];
      if (amt === null || pr === null || pr === undefined || rec.onchain_debt === null) continue;
      const val = BigInt(amt) * BigInt(pr) / (10n ** 36n);
      if (val >= BigInt(P.min_debt)) { Q = { rank: rec.rank, k: rec.k, wi, amount: amt, price: pr, debt: rec.onchain_debt, value_usdc_raw: val.toString() }; break; }
    }
    S.quote_target = Q;
    if (!Q) { S.quote_status = 'NO_SIZABLE_WETH_COLLATERAL'; return await tail(); }
    for (const fee of P.tiers) {
      if (S.reads + 1 > P.max_reads) { S.skips.push('R4_pool_' + fee + '_budget'); continue; }
      const pj = await call('R4_pool_' + fee, P.factory, P.sel.getPool + pad(P.weth) + pad(P.usdc) + pad('0x' + fee.toString(16)));
      if (!pj) return;
      const r = word(pj); S.pools[fee] = (r && r.length >= 66) ? ('0x' + r.slice(26, 66)) : null;
    }
    S.stage = 'R5';
    const exists = (f) => !!S.pools[f] && lc(S.pools[f]) !== lc(P.zero);
    const t1 = P.tiers.find(exists);
    if (!t1) { S.quote_status = 'NO_POOL_FOUND'; return await tail(); }
    const plan = [{ tag: 'full', amount: Q.amount, fee: t1 }];
    if (t1 !== 3000 && exists(3000)) plan.push({ tag: 'full', amount: Q.amount, fee: 3000 });
    const col = S.census[Q.k].collaterals[Q.wi], WAD = 10n ** 18n;
    if (isDec(col.lltv) && isDec(col.cursor)) {
      const ml = WAD * WAD / (WAD - BigInt(col.cursor) * (WAD - BigInt(col.lltv)) / WAD);
      for (const cap of P.capitals) {
        const dq = BigInt(Q.debt), r = dq < BigInt(cap) ? dq : BigInt(cap);
        const sz = (r * ml / WAD) * (10n ** 36n) / BigInt(Q.price);
        if (sz > 0n && sz < BigInt(Q.amount) && !plan.some((y) => y.amount === sz.toString())) plan.push({ tag: 'cap_' + cap, amount: sz.toString(), fee: t1, repaid: r.toString(), max_lif: ml.toString() });
      }
    }
    S.quote_plan = plan;
    for (let q = 0; q < plan.length; q++) {
      if (S.reads + 1 > P.max_reads) { S.skips.push('R5_quote_' + q + '_budget'); break; }
      const x = plan[q];
      const data = P.sel.quote + pad(P.weth) + pad(P.usdc) + pad('0x' + BigInt(x.amount).toString(16)) + pad('0x' + x.fee.toString(16)) + pad('0x0');
      const qj = await call('R5_quote_' + q, P.quoter, data);
      if (!qj) return;
      S.quotes.push(Object.assign({}, x, { result: word(qj) }));
    }
    S.quote_status = 'RUN';
    return await tail();
  }

  async function tail() {
    S.stage = 'R6';
    if (S.reads + 1 <= P.max_reads) {
      const rc = await rpc('R6_receipt', 'eth_getTransactionReceipt', [P.tx]);
      if (!rc) return;
      const res = rc.result;
      if (res && isHex(res.gasUsed)) S.receipt_gas = res.gasUsed;
      if (res && isHex(res.blockNumber)) {
        if (S.reads + 1 <= P.max_reads) { if (!(await rpc('R6_receipt_block', 'eth_getBlockByNumber', [res.blockNumber, false]))) return; }
        else S.skips.push('R6_block_budget');
      }
    } else S.skips.push('R6_budget');
    S.stage = 'R7';
    if (S.reads + 1 <= P.max_reads) { if (!(await call('R7_l1_fee_upper_bound', P.gpo, P.sel.l1ub + pad('0x' + P.l1_tx_size.toString(16))))) return; }
    else S.skips.push('R7_l1_budget');
    S.op_gas = S.receipt_gas || ('0x' + P.op_gas_default.toString(16));
    if (S.reads + 1 <= P.max_reads) { if (!(await call('R7_operator_fee', P.gpo, P.sel.opfee + pad(S.op_gas)))) return; }
    else S.skips.push('R7_op_budget');
  }

  async function finalize() {
    S.stage = 'FINAL';
    const doc = { protocol: 'morpho-midnight-probe-002', hashes: S.hashes, cfg: P, listed_collaterals: LCOL, t0_ms: S.t0, end_ms: now(), reads: S.reads, bytes: S.bytes,
      stopped: S.stopped, skips: S.skips, marks: S.marks, discovery_cursor: S.discovery_cursor, discovery_items: S.discovery_items, upcoming: S.upcoming,
      census: S.census, spot_candidates: S.spot_candidates === undefined ? null : S.spot_candidates, spot: S.spot, oracle_prices: S.oracle_prices,
      block: S.block, block_ts: S.block_ts, quote_target: S.quote_target, quote_status: S.quote_status, pools: S.pools, quote_plan: S.quote_plan,
      quotes: S.quotes, receipt_gas: S.receipt_gas, op_gas: S.op_gas, rows: S.rows };
    const raw = enc.encode(JSON.stringify(doc));
    const rawSha = hex(await crypto.subtle.digest('SHA-256', raw));
    const gz = new Uint8Array(await new Response(new Blob([raw]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer());
    const gzSha = hex(await crypto.subtle.digest('SHA-256', gz));
    const o = new Uint16Array(Math.ceil(gz.length * 8 / 14)); let acc = 0, bits = 0, n = 0;
    for (let i = 0; i < gz.length; i++) { acc = (acc << 8) | gz[i]; bits += 8; while (bits >= 14) { bits -= 14; o[n++] = 0x4E00 + ((acc >> bits) & 0x3FFF); } acc &= (1 << bits) - 1; }
    if (bits > 0) o[n++] = 0x4E00 + ((acc << (14 - bits)) & 0x3FFF);
    let body = ''; for (let i = 0; i < n; i += 8192) body += String.fromCharCode.apply(null, o.subarray(i, Math.min(n, i + 8192)));
    const summary = Object.assign(prog(), { done: true, raw_bytes: raw.length, raw_sha256: rawSha, gz_bytes: gz.length, gz_sha256: gzSha, enc_chars: body.length,
      skips: S.skips, quote_status: S.quote_status });
    S.final = { type: 'done', summary, enc: body, gz_bytes: gz.length, gz_sha256: gzSha, raw_sha256: rawSha };
    postMessage(S.final);
  }

  async function run(m) {
    S.hashes = { worker_sha256: m.worker_sha256 || null, launcher_sha256: m.launcher_sha256 || null, lst_instance: m.lst_instance || null };
    try {
      await apiPhase();
      if (!S.stopped) await rpcPhase();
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
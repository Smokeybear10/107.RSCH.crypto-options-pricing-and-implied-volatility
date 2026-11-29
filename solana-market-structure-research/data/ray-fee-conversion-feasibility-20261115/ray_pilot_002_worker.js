function RAYP2W() {
  'use strict';
  // RAY collection-link pilot 002 worker. Public anonymous GET/POST reads only. No keys, no wallet, no signing.
  const P = {
    rpc: 'https://solana-rpc.publicnode.com', api: 'https://api-v3.raydium.io', jup: 'https://lite-api.jup.ag/swap/v1/quote',
    discovery_path: '/pools/info/list-v2?size=100&hasReward=false&sortField=fee24h&sortType=desc',
    clmm: 'CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK', cpmm: 'CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C',
    mints: { ray: '4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R', usdc: 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v' },
    owners: { clmm_collector: 'projjosVCPQH49d5em7VYS7fJZzaqKixqKtus7yk416', cpmm_collector: 'ProCXqRcXJjoUd1RNoo28bSizAA6EEqt9wURZYPDc5u',
      ray_buyback_holding: 'DdHDoz94o2WJmD9myRobHCwtx1bESpHTd4SSPe6VEZaz', program_admin: 'GThUX1Atko4tqhN2NaiTazWSeFWMuiUvfFnyJyUghFMJ' },
    pairs: [['clmm_collector', 'ray'], ['clmm_collector', 'usdc'], ['cpmm_collector', 'ray'], ['cpmm_collector', 'usdc'], ['ray_buyback_holding', 'ray']],
    atas: { 'clmm_collector:ray': 'CAVvfNWWPK3E3omyEDkvh55B9YeYAoydiJpagMY7M6KX', 'clmm_collector:usdc': 'J2qVJJK9CeCVSMQtbUwi8KJiMZfETZUHSawM3E4AgJpS',
      'cpmm_collector:ray': '2UYALq5MMJbDsxyftrjWjP1jDfQ3iQHXTEXh6zGxoo9H', 'cpmm_collector:usdc': 'GSM8xeYHgjfgvYsq1tAV1uYMu7wdKpGFr3NGzM1jCnAe',
      'ray_buyback_holding:ray': 'BEVT2yGq2rvvPCnMipktFWxJaouidExC7scW9GHhMuzi' },
    wallet_order: ['clmm_collector', 'cpmm_collector', 'ray_buyback_holding', 'program_admin'],
    panel_max: 20, gma_batch: 10, max_reads: 250, max_bytes: 30e6, max_wall_ms: 1200000,
    gap_ms: 1010, jup_gap_ms: 3010, fetch_timeout_ms: 30000,
    window_ms: 720000, pause_before_sigs_ms: 15000, sig_limit: 1000, sig_max_pages: 3,
    tx_stop_reads: 246, tx_stop_ms: 1080000, jup_period_ms: 300000, jup_phase_ms: [80000, 290000],
    quote_usdc_raw: ['1000000000', '10000000000'], slippage_bps: 50
  };
  const S = { started: false, t0: null, reads: 0, bytes: 0, stopped: null, stage: 'init', rows: [], lastStart: 0, lastJup: 0, hashes: null,
    marks: {}, panel: [], configs: [], balA: null, balB: null, window: null, watched: [], sigs: {}, candidates: [], failedInWindow: 0,
    tx: { fetched: 0, nulls: 0, stop: null }, final: null };
  const now = () => Date.now();
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const enc = new TextEncoder();
  const hex = (b) => Array.from(new Uint8Array(b)).map((x) => x.toString(16).padStart(2, '0')).join('');
  const A58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz';
  const b58 = (u8) => { let n = 0n; for (const b of u8) n = (n << 8n) | BigInt(b); let s = ''; while (n > 0n) { s = A58[Number(n % 58n)] + s; n /= 58n; } for (const b of u8) { if (b === 0) s = '1' + s; else break; } return s; };
  const b64u8 = (s) => { const bin = atob(s); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; };
  const prog = () => ({ type: 'progress', stage: S.stage, reads: S.reads, bytes: S.bytes, stopped: S.stopped, t0: S.t0, now: now(),
    elapsed_s: S.t0 === null ? 0 : Math.round((now() - S.t0) / 1000), candidates: S.candidates.length, fetched: S.tx.fetched, tx_stop: S.tx.stop });

  async function req(label, kind, url, body) {
    if (S.stopped) return null;
    if (S.reads >= P.max_reads) { S.stopped = 'REQUEST_CAP'; return null; }
    let wait = Math.max(0, S.lastStart + P.gap_ms - now());
    if (kind === 'jup') wait = Math.max(wait, S.lastJup + P.jup_gap_ms - now());
    if (S.t0 !== null && now() + wait - S.t0 > P.max_wall_ms) { S.stopped = 'WALL_CAP'; return null; }
    if (wait > 0) await sleep(wait);
    const send = now();
    if (S.t0 === null) S.t0 = send;
    S.reads++; S.lastStart = send; if (kind === 'jup') S.lastJup = send;
    let status = -1, text = '', err = null;
    const ctl = new AbortController(); const to = setTimeout(() => ctl.abort(), P.fetch_timeout_ms);
    try {
      const r = await fetch(url, body ? { method: 'POST', headers: { 'content-type': 'application/json' }, body, signal: ctl.signal } : { signal: ctl.signal });
      status = r.status; text = await r.text();
    } catch (e) { err = String((e && e.message) || e).slice(0, 300); }
    clearTimeout(to);
    const recv = now(), nb = enc.encode(text).length;
    S.bytes += nb;
    S.rows.push({ i: S.rows.length, stage: S.stage, label, kind, url, body: body || null, send_ms: send, recv_ms: recv, status, err, bytes: nb, text });
    let j = null, ok = false;
    if (status === 429) S.stopped = 'HTTP_429';
    else if (err) S.stopped = 'FETCH_ERROR';
    else if (status !== 200) S.stopped = 'HTTP_' + status;
    else { try { j = JSON.parse(text); ok = true; } catch (e) { S.stopped = 'UNPARSEABLE'; } }
    if (ok && kind === 'rpc' && (!j || typeof j !== 'object' || j.error !== undefined || !('result' in j))) { ok = false; S.stopped = 'RPC_ERROR'; }
    if (ok && kind === 'api' && (!j || j.success !== true)) { ok = false; S.stopped = 'API_UNSUCCESSFUL'; }
    if (!S.stopped && S.bytes > P.max_bytes) S.stopped = 'BYTE_CAP';
    if (!S.stopped && recv - S.t0 > P.max_wall_ms) S.stopped = 'WALL_CAP';
    postMessage(prog());
    return ok ? j : null;
  }
  const rpc = (label, method, params) => req(label, 'rpc', P.rpc, JSON.stringify({ jsonrpc: '2.0', id: 1, method, params }));

  async function discovery() {
    S.stage = 'S1';
    const j = await req('S1_discovery_fee24h', 'api', P.api + P.discovery_path, null);
    if (!j) return;
    const d = j.data; const list = Array.isArray(d) ? d : (d && Array.isArray(d.data) ? d.data : []);
    S.panel = list.filter((x) => x && (x.programId === P.clmm || x.programId === P.cpmm)).slice(0, P.panel_max).map((x) => ({ id: x.id, programId: x.programId }));
    if (!S.panel.length && !S.stopped) S.stopped = 'EMPTY_PANEL';
  }

  async function balances(tag) {
    S.stage = tag === 'A' ? 'S3' : 'S5';
    const keys = P.pairs.map(([o, m]) => P.atas[o + ':' + m]);
    const j = await rpc(S.stage + '_balances_' + tag, 'getMultipleAccounts', [keys, { encoding: 'jsonParsed', commitment: 'confirmed' }]);
    if (!j) return null;
    return { slot: j.result && j.result.context ? j.result.context.slot : null };
  }

  async function panelState(tag) {
    S.stage = tag === 'A' ? 'S4' : 'S6';
    const ids = S.panel.map((x) => x.id); const res = [];
    for (let i = 0; i < ids.length; i += P.gma_batch) {
      const j = await rpc(S.stage + '_panel_' + tag + '_batch' + (i / P.gma_batch), 'getMultipleAccounts', [ids.slice(i, i + P.gma_batch), { encoding: 'base64', commitment: 'confirmed' }]);
      if (!j) return;
      res.push(j);
      if (S.stopped) return;
    }
    if (tag !== 'A') return;
    const cfg = [];
    for (const j of res) for (const a of ((j.result && j.result.value) || [])) {
      if (!a || !a.data || !a.data[0]) continue;
      const off = a.owner === P.clmm ? 9 : (a.owner === P.cpmm ? 8 : -1); if (off < 0) continue;
      const u = b64u8(a.data[0]); if (u.length < off + 32) continue;
      const c = b58(u.slice(off, off + 32)); if (!cfg.includes(c)) cfg.push(c);
    }
    S.configs = cfg.slice(0, 2 * P.gma_batch);
    for (let i = 0; i < S.configs.length; i += P.gma_batch) {
      const j = await rpc('S4_configs_batch' + (i / P.gma_batch), 'getMultipleAccounts', [S.configs.slice(i, i + P.gma_batch), { encoding: 'base64', commitment: 'confirmed' }]);
      if (!j || S.stopped) return;
    }
  }

  async function signatures() {
    S.stage = 'S7';
    if (!S.balA || !S.balB || typeof S.balA.slot !== 'number' || typeof S.balB.slot !== 'number') { S.stopped = 'MISSING_BALANCE_SLOTS'; return; }
    S.window = { lo: S.balA.slot, hi: S.balB.slot };
    const seen = new Set(), watched = [];
    for (const [o, m] of P.pairs) { const a = P.atas[o + ':' + m]; if (!seen.has(a)) { seen.add(a); watched.push({ address: a, kind: 'token_account', owner: o, mint: m }); } }
    for (const o of P.wallet_order) { const a = P.owners[o]; if (!seen.has(a)) { seen.add(a); watched.push({ address: a, kind: 'wallet', owner: o, mint: null }); } }
    S.watched = watched;
    for (const w of watched) {
      const st = { pages: 0, entries: [], covered: false, end_of_history: false, gap: false, newest_slot: null, oldest_slot: null };
      S.sigs[w.address] = st;
      let before = null;
      while (!S.stopped && st.pages < P.sig_max_pages) {
        const cfg = { limit: P.sig_limit, commitment: 'confirmed' }; if (before) cfg.before = before;
        const j = await rpc('S7_sigs_' + w.kind + '_' + w.owner + '_' + (w.mint || 'wallet') + '_' + w.address.slice(0, 8) + '_p' + st.pages, 'getSignaturesForAddress', [w.address, cfg]);
        if (!j) break;
        st.pages++;
        const page = Array.isArray(j.result) ? j.result : [];
        for (const e of page) st.entries.push({ signature: e.signature, slot: e.slot, failed: e.err !== null && e.err !== undefined });
        if (page.length) { if (st.newest_slot === null) st.newest_slot = page[0].slot; st.oldest_slot = page[page.length - 1].slot; }
        if (page.length < P.sig_limit) { st.end_of_history = true; st.covered = true; break; }
        if (page[page.length - 1].slot <= S.window.lo) { st.covered = true; break; }
        before = page[page.length - 1].signature;
      }
      if (!st.covered && !S.stopped) st.gap = true;
      if (S.stopped) return;
    }
    const cand = new Map(), failed = new Set();
    for (const w of watched) {
      const pr = w.kind === 'token_account' ? 1 : 2;
      for (const e of S.sigs[w.address].entries) {
        if (!(e.slot > S.window.lo && e.slot <= S.window.hi)) continue;
        if (e.failed) { failed.add(e.signature); continue; }
        const c = cand.get(e.signature);
        if (!c) cand.set(e.signature, { signature: e.signature, slot: e.slot, priority: pr, lists: [w.address], fetched: false, null: false });
        else { c.priority = Math.min(c.priority, pr); if (!c.lists.includes(w.address)) c.lists.push(w.address); }
      }
    }
    S.failedInWindow = failed.size;
    S.candidates = [...cand.values()].sort((a, b) => a.priority - b.priority || a.slot - b.slot || (a.signature < b.signature ? -1 : (a.signature > b.signature ? 1 : 0)));
  }

  async function transactions() {
    S.stage = 'S8';
    for (const c of S.candidates) {
      if (S.stopped) return;
      if (S.reads >= P.tx_stop_reads) { S.tx.stop = 'TX_READ_RESERVE'; return; }
      if (now() - S.t0 >= P.tx_stop_ms) { S.tx.stop = 'TX_TIME_RESERVE'; return; }
      const j = await rpc('S8_tx_' + c.signature.slice(0, 16), 'getTransaction', [c.signature, { encoding: 'jsonParsed', maxSupportedTransactionVersion: 0, commitment: 'confirmed' }]);
      if (!j) return;
      c.fetched = true; c.null = j.result === null; S.tx.fetched++; if (c.null) S.tx.nulls++;
    }
    S.tx.stop = 'ALL_CANDIDATES_FETCHED';
  }

  async function quote(label, inM, outM, amt) {
    const g = Math.max(0, S.lastStart + P.gap_ms - now(), S.lastJup + P.jup_gap_ms - now());
    if (g > 0) { if (now() + g - S.t0 > P.max_wall_ms) { S.stopped = 'WALL_CAP'; return null; } await sleep(g); }
    for (;;) {
      if (S.stopped) return null;
      const ph = now() % P.jup_period_ms;
      if (ph >= P.jup_phase_ms[0] && ph <= P.jup_phase_ms[1]) break;
      const w = ph < P.jup_phase_ms[0] ? P.jup_phase_ms[0] - ph : P.jup_period_ms - ph + P.jup_phase_ms[0];
      if (now() + w - S.t0 > P.max_wall_ms) { S.stopped = 'WALL_CAP'; return null; }
      await sleep(w + 5);
    }
    return req(label, 'jup', P.jup + '?inputMint=' + inM + '&outputMint=' + outM + '&amount=' + amt + '&slippageBps=' + P.slippage_bps, null);
  }

  async function quotes() {
    S.stage = 'S9';
    for (let k = 0; k < P.quote_usdc_raw.length; k++) {
      const jb = await quote('S9_quote_buy_' + k, P.mints.usdc, P.mints.ray, P.quote_usdc_raw[k]);
      if (!jb) return;
      const out = String(jb.outAmount === undefined ? '' : jb.outAmount);
      if (!/^[0-9]+$/.test(out)) { S.marks.quote_note = 'buy quote ' + k + ' has no integer outAmount'; return; }
      const js = await quote('S9_quote_sell_' + k, P.mints.ray, P.mints.usdc, out);
      if (!js) return;
    }
  }

  async function finalize() {
    S.stage = 'FINAL';
    const doc = { protocol: 'ray-collection-link-pilot-002', hashes: S.hashes, cfg: P, t0_ms: S.t0, end_ms: now(), reads: S.reads, bytes: S.bytes,
      stopped: S.stopped, marks: S.marks, panel: S.panel, configs: S.configs, window: S.window, watched: S.watched,
      sig_summary: Object.fromEntries(Object.entries(S.sigs).map(([a, s]) => [a, { pages: s.pages, entries: s.entries.length, covered: s.covered, end_of_history: s.end_of_history, gap: s.gap, newest_slot: s.newest_slot, oldest_slot: s.oldest_slot }])),
      candidates: S.candidates, failed_in_window_distinct: S.failedInWindow, tx: S.tx, rows: S.rows };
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
      if (!S.stopped) { S.balA = await balances('A'); S.marks.balances_A_done_ms = now(); }
      if (!S.stopped) await panelState('A');
      if (!S.stopped) {
        S.stage = 'WAIT';
        const target = S.marks.balances_A_done_ms + P.window_ms;
        if (target - S.t0 > P.max_wall_ms) S.stopped = 'WALL_CAP';
        while (!S.stopped && now() < target) { await sleep(Math.min(5000, target - now())); postMessage(prog()); }
      }
      if (!S.stopped) { S.balB = await balances('B'); S.marks.balances_B_done_ms = now(); }
      if (!S.stopped) await panelState('B');
      if (!S.stopped) { S.stage = 'PAUSE'; await sleep(P.pause_before_sigs_ms); }
      if (!S.stopped) await signatures();
      if (!S.stopped) await transactions();
      if (!S.stopped) await quotes();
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
'use strict';
// Protocol 005 recorder (Web Worker). Public GET/POST market-data requests only. No keys, no signing.
let CFG = null, ST = null;
const SOL = 'So11111111111111111111111111111111111111112';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const nowMs = () => Date.now();
const perfMs = () => performance.timeOrigin + performance.now();
const hex = buf => Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, '0')).join('');

function newState() {
  return {
    seq: 0, buf: [], bufBytes: 0, segs: [], segBytes: 0, k: 0, segOpenedMs: nowMs(),
    counts: {}, ok: {}, fail: {}, http429: {}, consec: {}, pausedUntil: {}, capped: {},
    bytesRx: 0, stopping: false, stopReason: null, stopMs: null, final: false,
    lastStateSlot: null, stateHist: [], lowChecks: 0, lastSend: {}, minGap: {},
    loops: {}, started: nowMs(), sizes: null, errors: []
  };
}

function totalCount() { return Object.values(ST.counts).reduce((a, b) => a + b, 0); }

function stop(reason) {
  if (ST.stopping) return;
  ST.stopping = true; ST.stopReason = reason; ST.stopMs = nowMs();
  flushSeg('stop').then(() => { ST.final = true; beat(); });
}

function paused(stream) { return (ST.pausedUntil[stream] || 0) > nowMs(); }

async function req(stream, label, url, body, meta) {
  if (ST.stopping) return null;
  if (nowMs() >= CFG.end_ms) { stop('END_TIME'); return null; }
  const c = ST.counts[stream] || 0;
  if (c >= CFG.caps[stream]) { ST.capped[stream] = true; return null; }
  if (totalCount() >= CFG.caps.total) { stop('TOTAL_REQUEST_CAP'); return null; }
  const gapNeed = CFG.gap_ms[stream] || 0;
  if (gapNeed && ST.lastSend[stream]) { const g = nowMs() - ST.lastSend[stream]; if (g < gapNeed) await sleep(gapNeed - g + 5); }
  if (ST.stopping || nowMs() >= CFG.end_ms) return null;
  ST.counts[stream] = c + 1;
  const send_ms = nowMs(), perf_send_ms = perfMs();
  if (ST.lastSend[stream]) { const g = send_ms - ST.lastSend[stream]; ST.minGap[stream] = ST.minGap[stream] === undefined ? g : Math.min(ST.minGap[stream], g); }
  ST.lastSend[stream] = send_ms;
  let status = -1, text = '', err = null;
  const ctl = new AbortController(); const to = setTimeout(() => ctl.abort(), CFG.timeout_ms);
  try {
    const opts = body ? { method: 'POST', headers: { 'content-type': 'application/json' }, body, signal: ctl.signal } : { signal: ctl.signal };
    const r = await fetch(url, opts); status = r.status; text = await r.text();
  } catch (e) { err = String((e && e.message) || e).slice(0, 300); }
  clearTimeout(to);
  const recv_ms = nowMs(), perf_ms = perfMs();
  ST.bytesRx += text.length;
  const ok = status === 200 && !err;
  if (ok) { ST.ok[stream] = (ST.ok[stream] || 0) + 1; ST.consec[stream] = 0; }
  else {
    ST.fail[stream] = (ST.fail[stream] || 0) + 1; ST.consec[stream] = (ST.consec[stream] || 0) + 1;
    if (status === 429) ST.http429[stream] = (ST.http429[stream] || 0) + 1;
    const back = ST.consec[stream] >= 5 ? CFG.long_pause_ms : (CFG.backoff_ms[stream] || 10000);
    ST.pausedUntil[stream] = nowMs() + back;
    if (ST.errors.length < 200) ST.errors.push([recv_ms, stream, label, status, err]);
  }
  push({ seq: ++ST.seq, inst: CFG.instance_id, stream, label, url, body: body || null, send_ms, recv_ms, perf_send_ms, perf_ms, status, err, bytes: text.length, meta: meta || null, text });
  if (ST.bytesRx > CFG.caps.bytes_rx) stop('BYTES_RX_CAP');
  return { ok, status, text };
}

function push(rec) {
  const line = JSON.stringify(rec);
  ST.buf.push(line); ST.bufBytes += line.length;
  if (ST.bufBytes >= CFG.raw_flush_bytes) flushSeg('size');
}

let flushing = Promise.resolve();
function flushSeg(why) {
  if (!ST.buf.length) return flushing;
  const lines = ST.buf; ST.buf = []; ST.bufBytes = 0; ST.segOpenedMs = nowMs();
  const k = ST.k++;
  flushing = flushing.then(async () => {
    const enc = new TextEncoder().encode(lines.join('\n') + '\n');
    const gz = new Uint8Array(await new Response(new Blob([enc]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer());
    const sh = hex(await crypto.subtle.digest('SHA-256', gz));
    const rsh = hex(await crypto.subtle.digest('SHA-256', enc));
    const a = JSON.parse(lines[0]), b = JSON.parse(lines[lines.length - 1]);
    ST.segs.push({ k, n: lines.length, seq_from: a.seq, seq_to: b.seq, t_from: a.send_ms, t_to: b.recv_ms, raw_bytes: enc.length, raw_sha256: rsh, gz_bytes: gz.length, sha256: sh, why, made_ms: nowMs(), exported: false, data: gz });
    ST.segBytes += gz.length;
    if (ST.segBytes > CFG.caps.seg_mem_bytes) stop('SEGMENT_MEMORY_CAP');
  }).catch(e => { if (ST.errors.length < 200) ST.errors.push([nowMs(), 'seg', why, -1, String(e)]); });
  return flushing;
}

function nextAligned(period, offset) { const t = nowMs(); return Math.floor((t - offset) / period + 1) * period + offset; }
async function sleepUntil(ms) { while (!ST.stopping) { const d = ms - nowMs(); if (d <= 0) return true; await sleep(Math.min(d, 2000)); } return false; }
function live() { return !ST.stopping && nowMs() < CFG.end_ms; }

function b64u8(s) { const bin = atob(s); const u = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i); return u; }
function rateFromPool(b64) { const u = b64u8(b64); const dv = new DataView(u.buffer); return Number(dv.getBigUint64(258, true)) / Number(dv.getBigUint64(266, true)); }

function gmaBody() { return JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'getMultipleAccounts', params: [CFG.state_keys, { encoding: 'base64', commitment: 'confirmed' }] }); }

function quickStateOk(text) {
  try {
    const j = JSON.parse(text); const v = j.result.value; const slot = j.result.context.slot;
    if (!Array.isArray(v) || v.length !== CFG.state_keys.length || v.some(x => !x)) return false;
    if (ST.lastStateSlot !== null && slot <= ST.lastStateSlot) return false;
    ST.lastStateSlot = slot; return true;
  } catch (e) { return false; }
}

async function stateLoop() {
  const epochBody = JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'getEpochInfo', params: [{ commitment: 'confirmed' }] });
  while (live()) {
    if (!(await sleepUntil(nextAligned(CFG.state_period_ms, CFG.state_offset_ms)))) break;
    if (!live()) break;
    ST.loops.state = nowMs();
    let valid = false;
    if (!paused('rpc')) {
      const r = await req('rpc', 'state_gma', CFG.rpc, gmaBody(), { kind: 'state' });
      valid = !!(r && r.ok && quickStateOk(r.text));
      await req('rpc', 'state_epoch', CFG.rpc, epochBody, { kind: 'epoch' });
    }
    ST.stateHist.push([nowMs(), valid ? 1 : 0]);
    const cut = nowMs() - 3600000; while (ST.stateHist.length && ST.stateHist[0][0] < cut) ST.stateHist.shift();
  }
}

async function quotesLoop() {
  while (live()) {
    const due = nextAligned(CFG.quote_period_ms, CFG.quote_offset_ms);
    if (!(await sleepUntil(due))) break;
    if (!live()) break;
    ST.loops.quotes = nowMs();
    const cyc = Math.round((due - CFG.quote_offset_ms) / CFG.quote_period_ms);
    await req('cb', 'cb_ticker', CFG.cb_url, null, { cyc });
    outer: for (const L of CFG.universe) {
      for (const [dir, sz] of [['buy', 1], ['sell', 1], ['buy', 10], ['sell', 10]]) {
        if (!live()) break outer;
        if (paused('jup')) { if (ST.pausedUntil.jup - nowMs() > 60000) break outer; await sleepUntil(ST.pausedUntil.jup); }
        const amt = dir === 'buy' ? ST.sizes['S' + sz] : ST.sizes[L.sym]['L' + sz];
        const inM = dir === 'buy' ? SOL : L.mint, outM = dir === 'buy' ? L.mint : SOL;
        await req('jup', `${L.sym}_${dir}_${sz}k`, `${CFG.jup}?inputMint=${inM}&outputMint=${outM}&amount=${amt}&slippageBps=50`, null, { cyc, lst: L.sym, dir, sz, amount: amt });
      }
    }
  }
}

async function clockLoop() {
  while (live()) {
    if (!(await sleepUntil(nextAligned(CFG.clock_period_ms, CFG.clock_offset_ms)))) break;
    if (!live()) break;
    ST.loops.clock = nowMs();
    if (ST.lastStateSlot === null || paused('rpc')) continue;
    let slot = ST.lastStateSlot;
    for (let a = 0; a < 2; a++) {
      const r = await req('rpc', 'clock_blocktime', CFG.rpc, JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'getBlockTime', params: [slot] }), { kind: 'clock', slot });
      let good = false; try { good = !!(r && r.ok && JSON.parse(r.text).result); } catch (e) {}
      if (good) break; slot -= 10; await sleep(2000);
    }
  }
}

async function perfLoop() {
  while (live()) {
    if (!(await sleepUntil(nextAligned(CFG.perf_period_ms, CFG.perf_offset_ms)))) break;
    if (!live()) break;
    ST.loops.perf = nowMs();
    if (!paused('rpc')) await req('rpc', 'perf_samples', CFG.rpc, JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'getRecentPerformanceSamples', params: [1] }), { kind: 'perf' });
  }
}

async function dexLoop() {
  let due = ST.started + CFG.dex_first_ms;
  while (live()) {
    if (!(await sleepUntil(due))) break;
    if (!live()) break;
    ST.loops.dex = nowMs();
    const poll = Math.round((due - ST.started - CFG.dex_first_ms) / CFG.dex_period_ms);
    for (const p of CFG.dex_pools) {
      if (!live()) break;
      if (paused('gt')) await sleepUntil(ST.pausedUntil.gt);
      await req('gt', `gt_trades_${p.lst}_${p.dex}`, `${CFG.gt}/networks/solana/pools/${p.id}/trades?trade_volume_in_usd_greater_than=1000`, null, { poll, lst: p.lst, pool: p.id, dex: p.dex });
    }
    due += CFG.dex_period_ms;
  }
}

async function monitorLoop() {
  let lastCheck = nowMs();
  while (!ST.final) {
    await sleep(Math.min(CFG.hb_ms, 15000));
    if (nowMs() >= CFG.end_ms && !ST.stopping) stop('END_TIME');
    if (!ST.stopping && nowMs() - ST.segOpenedMs >= CFG.seg_period_ms) flushSeg('time');
    if (!ST.stopping && nowMs() - lastCheck >= 300000) {
      lastCheck = nowMs();
      if (nowMs() - ST.started >= 3600000) {
        const n = ST.stateHist.length, v = ST.stateHist.reduce((s, x) => s + x[1], 0);
        if (n === 0 || v / n < 0.5) { ST.lowChecks++; if (ST.lowChecks >= 3) stop('STATE_FAILURE'); } else ST.lowChecks = 0;
      }
    }
    beat();
    if (ST.stopping) { await flushing; if (!ST.final) { ST.final = true; beat(); } }
  }
}

let lastBeat = 0;
function beat(force) { if (!force && nowMs() - lastBeat < 5000 && !ST.final) return; lastBeat = nowMs(); postMessage({ type: 'hb', status: status() }); }

function status() {
  const n = ST.stateHist.length, v = ST.stateHist.reduce((s, x) => s + x[1], 0);
  return {
    instance_id: CFG && CFG.instance_id, mode: CFG && CFG.mode, started_ms: ST.started, end_ms: CFG && CFG.end_ms, now_ms: nowMs(),
    stopping: ST.stopping, stop_reason: ST.stopReason, stop_ms: ST.stopMs, final: ST.final,
    counts: ST.counts, ok: ST.ok, fail: ST.fail, http429: ST.http429, capped: ST.capped, paused_until: ST.pausedUntil,
    min_gap_ms: ST.minGap, bytes_rx: ST.bytesRx, seq: ST.seq, buf_bytes: ST.bufBytes, seg_bytes: ST.segBytes,
    segs: ST.segs.map(s => { const o = Object.assign({}, s); delete o.data; return o; }),
    state_valid_last_hour: n ? v / n : null, state_samples_last_hour: n, last_state_slot: ST.lastStateSlot,
    loops: ST.loops, sizes: ST.sizes, errors_tail: ST.errors.slice(-10), n_errors: ST.errors.length
  };
}

async function configure() {
  let P0 = null, rates = null;
  for (let a = 0; a < 3 && (P0 === null || rates === null); a++) {
    if (a) await sleep(10000);
    const c = await req('cfg', 'cfg_cb_ticker', CFG.cb_url, null, { kind: 'config' });
    try { const p = Number(JSON.parse(c.text).price); if (p > 0) P0 = p; } catch (e) {}
    const s = await req('cfg', 'cfg_state_gma', CFG.rpc, gmaBody(), { kind: 'config' });
    try { const v = JSON.parse(s.text).result.value; rates = {}; CFG.universe.forEach((L, i) => { rates[L.sym] = rateFromPool(v[i].data[0]); }); } catch (e) { rates = null; }
  }
  if (P0 === null || rates === null) { stop('CONFIG_FAILURE'); return false; }
  const S1 = Math.round(1000 / P0 * 1e9);
  const sizes = { P0, S1, S10: 10 * S1 };
  for (const L of CFG.universe) { const L1 = Math.round(S1 / rates[L.sym]); sizes[L.sym] = { R0: rates[L.sym], L1, L10: 10 * L1 }; }
  ST.sizes = sizes;
  push({ seq: ++ST.seq, inst: CFG.instance_id, stream: 'cfg', label: 'config', url: null, body: null, send_ms: nowMs(), recv_ms: nowMs(), perf_send_ms: perfMs(), perf_ms: perfMs(), status: 200, err: null, bytes: 0, meta: null, text: JSON.stringify({ cfg: CFG, sizes, ua: (self.navigator && navigator.userAgent) || null, timeOrigin: performance.timeOrigin }) });
  return true;
}

async function main() {
  if (!(await configure())) return;
  const loops = [stateLoop(), quotesLoop(), clockLoop(), perfLoop()];
  if (CFG.dex_enabled) loops.push(dexLoop());
  await Promise.all(loops.map(p => p.catch(e => { if (ST.errors.length < 200) ST.errors.push([nowMs(), 'loop', '', -1, String(e)]); })));
  if (!ST.stopping) stop(nowMs() >= CFG.end_ms ? 'END_TIME' : 'LOOPS_EXITED');
}

onmessage = async (e) => {
  const m = e.data || {};
  const reply = (x) => postMessage(Object.assign({ type: 'reply', rid: m.rid }, x));
  if (m.cmd === 'init') {
    if (CFG) return reply({ error: 'already initialised' });
    CFG = m.cfg; ST = newState();
    monitorLoop(); main();
    return reply({ ok: true });
  }
  if (!CFG) return reply({ error: 'not initialised' });
  if (m.cmd === 'status') return reply({ status: status() });
  if (m.cmd === 'flush') { await flushSeg('manual'); return reply({ status: status() }); }
  if (m.cmd === 'stop') { stop(m.reason || 'MANUAL'); await flushing; return reply({ status: status() }); }
  if (m.cmd === 'export') {
    const pick = []; let tot = 0;
    for (const s of ST.segs) {
      if (m.ks ? !m.ks.includes(s.k) : s.exported) continue;
      if (pick.length && tot + s.gz_bytes > m.max_bytes) break;
      pick.push(s); tot += s.gz_bytes;
    }
    const blob = new Uint8Array(tot); let o = 0;
    for (const s of pick) { blob.set(s.data, o); o += s.gz_bytes; }
    return reply({ segs: pick.map(s => { const x = Object.assign({}, s); delete x.data; return x; }), blob });
  }
  if (m.cmd === 'ack') { for (const s of ST.segs) if (m.ks.includes(s.k)) s.exported = true; return reply({ status: status() }); }
  return reply({ error: 'unknown cmd' });
};

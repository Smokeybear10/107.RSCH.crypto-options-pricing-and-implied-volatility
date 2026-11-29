// Protocol 005 recorder bootstrap (runs in the built-in browser pane page). Usage: startRecorder005(mode, instanceId, workerSource)
// Duplicate guard: refuses while any instance in window.__lstrec005_all is not final and has a heartbeat younger than 180 s.
function startRecorder005(mode, instanceId, workerSource) {
  const W = window;
  W.__lstrec005_all = W.__lstrec005_all || {};
  for (const [id, o] of Object.entries(W.__lstrec005_all)) {
    const st = o.lastStatus;
    if (!(st && st.final) && Date.now() - o.lastHb < 180000) return { refused: true, reason: 'instance ' + id + ' alive' };
  }
  if (W.__lstrec005_all[instanceId]) return { refused: true, reason: 'instance id reused' };
  const t0 = Date.now();
  const pilot = mode === 'pilot';
  const cfg = {
    instance_id: instanceId, mode, protocol_sha256: '2d79971d58e3611beb3e94c8ee349b9bbb0f920e2dff6e2bea8f5399da78f957',
    start_ms: t0, end_ms: t0 + (pilot ? 20 * 60000 : 24 * 3600000),
    rpc: 'https://solana-rpc.publicnode.com', jup: 'https://lite-api.jup.ag/swap/v1/quote',
    cb_url: 'https://api.exchange.coinbase.com/products/SOL-USD/ticker', gt: 'https://api.geckoterminal.com/api/v2',
    universe: [
      { sym: 'JitoSOL', pool: 'Jito4APyf642JPZPx3hGc6WWJ8zPKtRbRs4P815Awbb', mint: 'J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn', reserve: 'BgKUXdS29YcHCFrPm5M8oLHiTzZaMDjsebggjoaQ6KFL', owner: 'SPoo1Ku8WFXoNDMHPsrGSTSG1Y47rzgn41SLUNakuHy' },
      { sym: 'JupSOL', pool: '8VpRhuxa7sUUepdY3kQiTmX9rS5vx4WgaXiAnXq4KCtr', mint: 'jupSoLaHXQiZZTSfEWMTRRgpnyFm8f6sZdosWBjx93v', reserve: 'FMAWbzuxsgbgndArunedwxXPA6sweaVUGGgadCpSxau2', owner: 'SPMBzsVUuoHA4Jm6KunbsotaahvVikZs1JyTW6iJvbn' },
      { sym: 'bbSOL', pool: '2aMLkB5p5gVvCwKkdSo5eZAL1WwhZbxezQr1wxiynRhq', mint: 'Bybit2vBJGhPF52GBdNaQfUJ6ZpThSgHBobjWZpLPb4B', reserve: '7huMsYqSXb1m4okiAJgQLPTamgHD2GvWhAou7vhzF51r', owner: 'SP12tWFxD9oJsVWNavTTBZvMbA6gkAmxtVgxdqvyvhY' }
    ],
    dex_pools: [
      { lst: 'JitoSOL', dex: 'orca', id: 'Hp53XEtt4S8SvPCXarsLSdGfZBuUr5mMmZmX2DRNXQKp' },
      { lst: 'JitoSOL', dex: 'meteora', id: 'BoeMUkCLHchTD31HdXsbDExuZZfcUppSLpYtV3LZTH6U' },
      { lst: 'JupSOL', dex: 'orca', id: 'DtYKbQELgMZ3ihFUrCcCs9gy4djcUuhwgR7UpxVpP2Tg' },
      { lst: 'JupSOL', dex: 'meteora', id: 'bNcdL9Hy85c9qb4hRavAUFtJUiyRPh3u96jerFqZQq6' },
      { lst: 'bbSOL', dex: 'byreal', id: '87pbGHxigtjdMovzkAAFEe8XFVTETjDomoEFfpSFd2yD' }
    ],
    dex_enabled: true,
    caps: pilot ? { rpc: 100, jup: 60, cb: 6, gt: 10, cfg: 6, total: 182, bytes_rx: 150e6, seg_mem_bytes: 50e6 }
                : { rpc: 4800, jup: 3700, cb: 320, gt: 90, cfg: 6, total: 8916, bytes_rx: 150e6, seg_mem_bytes: 50e6 },
    gap_ms: { jup: 3000, gt: 4000, rpc: 500, cb: 1000 },
    backoff_ms: { jup: 30000, rpc: 10000, gt: 60000, cb: 10000, cfg: 10000 }, long_pause_ms: 600000,
    timeout_ms: 20000, raw_flush_bytes: 20e6, seg_period_ms: 1800000, hb_ms: 15000,
    state_period_ms: 60000, state_offset_ms: 2000, quote_period_ms: 300000, quote_offset_ms: 10000,
    clock_period_ms: 600000, clock_offset_ms: 450000, perf_period_ms: 1800000, perf_offset_ms: 1060000,
    dex_first_ms: 60000, dex_period_ms: 7200000
  };
  cfg.state_keys = [...cfg.universe.map(u => u.pool), ...cfg.universe.map(u => u.mint), ...cfg.universe.map(u => u.reserve)];
  const w = new Worker(URL.createObjectURL(new Blob([workerSource], { type: 'text/javascript' })));
  const o = { id: instanceId, mode, worker: w, lastHb: Date.now(), hbs: 0, lastStatus: null, pending: {}, created_ms: t0, lastError: null };
  w.onmessage = (e) => {
    const m = e.data;
    if (m.type === 'hb') { o.lastHb = Date.now(); o.hbs++; o.lastStatus = m.status; }
    else if (m.type === 'reply') { const f = o.pending[m.rid]; if (f) { delete o.pending[m.rid]; f(m); } }
  };
  w.onerror = (e) => { o.lastError = String(e.message || e); };
  o.call = (cmd, args) => new Promise((res, rej) => {
    const rid = Math.random().toString(36).slice(2);
    o.pending[rid] = res; w.postMessage(Object.assign({ cmd, rid }, args || {}));
    setTimeout(() => { if (o.pending[rid]) { delete o.pending[rid]; rej(new Error('timeout ' + cmd)); } }, 60000);
  });
  W.__lstrec005_all[instanceId] = o; W.__lstrec005 = o;
  w.postMessage({ cmd: 'init', cfg, rid: 'init' });
  return { started: instanceId, start_ms: t0, end_ms: cfg.end_ms };
}

// Export helper: returns 'LST5 <inst> <ks> <nbytes> <blobSha> <bodySha>\n' + enc14(blob) [+ padding]
async function exportRecorder005(instanceId, maxBytes, ks) {
  const o = window.__lstrec005_all[instanceId];
  const r = await o.call('export', { max_bytes: maxBytes, ks: ks || null });
  if (!r.segs.length) return 'LST5EMPTY ' + instanceId;
  const mb = new TextEncoder().encode(JSON.stringify(r.segs));
  const blob = new Uint8Array(4 + mb.length + r.blob.length);
  new DataView(blob.buffer).setUint32(0, mb.length, true); blob.set(mb, 4); blob.set(r.blob, 4 + mb.length);
  const hx = (b) => Array.from(new Uint8Array(b)).map(x => x.toString(16).padStart(2, '0')).join('');
  const out = []; let acc = 0, bits = 0;
  for (let i = 0; i < blob.length; i++) { acc = (acc << 8) | blob[i]; bits += 8; while (bits >= 14) { bits -= 14; out.push(0x4E00 + ((acc >> bits) & 0x3FFF)); } acc &= (1 << bits) - 1; }
  if (bits > 0) out.push(0x4E00 + ((acc << (14 - bits)) & 0x3FFF));
  let body = ''; for (let i = 0; i < out.length; i += 8192) body += String.fromCharCode.apply(null, out.slice(i, i + 8192));
  const blobSha = hx(await crypto.subtle.digest('SHA-256', blob));
  const bodySha = hx(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(body)));
  const pad = body.length < 90000 ? '一'.repeat(90000 - body.length) : '';
  return `LST5 ${instanceId} ${r.segs.map(s => s.k).join(',')} ${blob.length} ${blobSha} ${bodySha}\n${body}${pad}`;
}

// Chunked export (added before any 24h data): splits the encoded body into <= 249,000-character parts so a
// segment larger than one tool result still transfers intact. Header: 'LST5C <eid> <i> <n> <partLen> <inst> <ks> <nbytes> <blobSha> <bodySha>'.
async function exportRecorder005c(instanceId, maxBytes, ks) {
  const s = await exportRecorder005(instanceId, maxBytes, ks);
  if (s.startsWith('LST5EMPTY')) return s;
  const nl = s.indexOf('\n'); const hdr = s.slice(5, nl).split(' ');
  const nb = Number(hdr[2]); const nsym = Math.ceil(nb * 8 / 14);
  const body = s.slice(nl + 1, nl + 1 + nsym);
  const CH = 249000, n = Math.ceil(body.length / CH), eid = Date.now().toString(36);
  window.__lst5_chunks = window.__lst5_chunks || {};
  window.__lst5_chunks[eid] = { body, n, hdr: hdr.join(' ') };
  return lst5Chunk(eid, 0);
}
function lst5Chunk(eid, i) {
  const e = window.__lst5_chunks[eid];
  const part = e.body.slice(i * 249000, (i + 1) * 249000);
  const pad = part.length < 90000 ? '一'.repeat(90000 - part.length) : '';
  return `LST5C ${eid} ${i} ${e.n} ${part.length} ${e.hdr}\n${part}${pad}`;
}

/* p006.js - protocol 006 (U.S. spot premium continuation in SOL): retrieval, parsing, data gates and the frozen analysis.
 * Specification: protocol-006.md (frozen together with this file and p006_check.py).
 * Browser: retrieval runs in the built-in browser pane (public GETs only; raw bodies stay in page memory).
 * Node: the pure parts (parsing, gates, analysis) also run offline for tests: const P6 = require('./p006.js').
 * No outcome is computed unless data gates G1-G5 pass. */
(function (root) {
  'use strict';
  const P6 = { VERSION: '006-frozen-1' };
  const HOUR = 3600, T0 = 1748736000, N = 12432;                 // grid: 2025-06-01T00:00Z .. 2026-10-31T23:00Z
  const IDX = { train0: 168, eval0: 3672, half2: 8016, last: N - 1 };
  const GRID0 = 1706745600, STEP = 300 * HOUR;                     // local Coinbase SOL-USD capture grid
  const LOCAL_SOL_SHA = {"38":"be191eb2dee325a0a57297b65f1e36a3941f01052a5f7f59f17db1072ed9469f","39":"aefb7cfbf924b49fa387037cc4bef884b88d673bbff235eae3f29d497bb49271","40":"f110a50c6d0eca0be8ba81500d46bce242652bb279a23c622f50d134c5ac6cfc","41":"323d440c592ef5522364140164e12c1d3a7f43f8af0d742b7a9768eac3add2aa","42":"6b7d1e2116478d1f149ae98f92cb34886e9723b3b10940327076b69cd1b6c644","43":"f07718832d65955e835af2b35f3898a725e8d5d262f996e824ec503b6f183faf","44":"0c73f8a2e88512a8f9bd9a8ab060afc446b318027cf83baf10ca443004f15733","45":"d51316fd3989457d5d524080abcfa17b1be96ef225e825adf77b10c23718e0b8","46":"f03e6edf029ddada3c5e3996315c26e299d7e5dc16e3e5afd3dd2c7881caf52c","47":"2dac24e4f8f5a6c88fe80e7acfd7cbe6375b89ecde025d136671230fca66f726","48":"ed891a999ff91619715458fd64d44dac1d505a1d08414efddbb35beaaedb301f","49":"257bcba5f9a0eefb187e8e8fc77b0c8a0e12f4b89a3cc7219ac5d463bb64f9ed","50":"749200d11d781b97759629c1c52d28de364057429198073113a5f370b528da18","51":"46b80a11d4b67c1dc2b866e550acdc05afe23f03be2658622fcc7a6be02ac373","52":"118ec5e79ef292e3a005b9aa5707d2435b2260140765948ccd59fdf5b261a626","53":"83a52298374953e9ded18fd1b353b6c93e0b68736fec4b9b2939ab44fa0a7da7","54":"becdfb0bfc548d2bea1ea40a5d982a094ea504617a4da1710696c917d7c1158a","55":"066fee556f239c20fb2ebb3d4f0d946520ff11772a7d30e89db3b166c97420f4","56":"6e8e77e000af4f41526d01091c7811ca9191a8f8dbea24620dffead26eff78b2","57":"346de2da45d050f950a76a45e456a5cd5f82da92ffbf3ee3b625c11e57106046","58":"ef532b7ed557d989763a5b3f625c77ae61f07a6ad8d207e15cb79442a6bd98bf","59":"0cc3ffd94ce345e2201bc49417a3cbb8034f542430dd7ccc9294fcd0d43d0532","60":"84cb77c6752a94dd584bd024dbcd11f2a228983e7576d3f9ac35676cbe7db56d","61":"9d844e537fa48aede251f79d2ccdc902ee992d131a0313e359eb7b944ce73275","62":"871a927374fc00c1a814996346f57fa3064442acc9fea508ab36a347bb3cfab2","63":"20151db55d64a9c1b2fa890f10b58166f24dc26a6246401f2176725aa91184f0","64":"4267a110cb4279c0c19a3f8a3a17675cb7c718cf5b0f129f6fd8f192cfb364fb","65":"fa1c735bc713b2a88ecf5416e373b0813e130a0d2f37f7c5cd5c30851a3d5a2e","66":"f834f63b95674819b4c074932dde93e4026dab7a14ccb189d0f2d27a32333510","67":"480580cce26782449aacb0b0bba48b379b72df94ba45931097c8b7bf2da24fbf","68":"668393a52fc2e815f0014409bce177cc1195cc874a02c1cacf53852ad8a2d33f","69":"0628d8dd00c38e574fb88701e4b488aec295dcbce85f1491d6a1770f4d92aabd","70":"acf0109f00e442b88249fc8c2094da39c70b0c5337224ddee57a6b1f41e09d0c","71":"9397d628a16b8911c62734797449cad56c182f764bdf5a03e8a6e019ee804f11","72":"f218cb5a564903e5ef2c4da58e6c9e8e1b4123e995471f36aa03e205c1cfc2a3","73":"680110d8f59b9d70a0183a49c2485ad3f9c8609967f5646199ee7547a02a16e9","74":"dfd0f1bcaff297d7d1da6cf18e48ec44e308dab5aebbbdd95edfaa38f584f6b7","75":"c247287e80b187743ad9e4af33887f2fe627dac9c820ebc9efac64c22ee22ac2","76":"1823de0c9f7426d608b0e1e9e01a45cfae83956f98ceb881fa07d9bd908fa4cb","77":"0d10eefe294d5954359859f1ee10ddf422dd5680a9383655c48dc6bdbf4446b2","78":"1c0ef79dac20c7941126ab67f689e0d3edb9ff0dc29eb4f33a8ea4d696ce542f","79":"831f064fbfced425a254db0f5c1ec95250f54cdfa2569357f6869ee5a8eba981","80":"2d594ce2aa561d0363090e52513b99466b049f82674a2bb089e8553c434b9711"};
  P6.CONST = { HOUR, T0, N, IDX, GRID0, STEP };
  P6.CAPS = { requests: 119, bytes: 25e6, seconds: 900, spacing_ms: 1100,
              per_source: { binance: { requests: 34, bytes: 8e6 }, coinbase: { requests: 85, bytes: 12e6 } } };
  P6.COST = { S1: 0.0010, S3: 0.0062, kraken_book: 0.00021,
              kraken_taker: [[0, 0.0080], [2500, 0.0060], [10000, 0.0038], [25000, 0.0035], [50000, 0.0030], [100000, 0.0025],
                             [250000, 0.0022], [500000, 0.0020], [1000000, 0.0018]] };
  P6.BOOT = { reps: 10000, seed: 6006 };

  // ---------------- manifest ----------------
  const iso = s => new Date(s * 1000).toISOString().replace('.000Z', 'Z');
  const cbUrl = (p, s, e) => 'https://api.exchange.coinbase.com/products/' + p + '/candles?granularity=3600&start=' + iso(s) + '&end=' + iso(e);
  P6.months = function () {
    const out = []; let y = 2025, m = 6;
    while (y < 2026 || (y === 2026 && m <= 10)) { out.push(y + '-' + String(m).padStart(2, '0')); m += 1; if (m > 12) { m = 1; y += 1; } }
    return out;
  };
  P6.manifest = function () {
    const out = [], last = T0 + (N - 1) * HOUR;
    for (const sym of ['SOLUSDT', 'BTCUSDT'])
      for (const ym of P6.months())
        out.push({ id: 'bn-' + sym + '-' + ym, source: 'binance', series: sym === 'SOLUSDT' ? 'B' : 'X', ym,
                   url: 'https://data.binance.vision/data/spot/monthly/klines/' + sym + '/1h/' + sym + '-1h-' + ym + '.zip' });
    for (let k = 38; k <= 80; k++) {
      const s = GRID0 + k * STEP, e = s + 299 * HOUR;
      out.push({ id: 'cb-SOL-USD-k' + k, source: 'coinbase', series: 'C', k, start: s, end: e, url: cbUrl('SOL-USD', s, e) });
    }
    for (let s = T0; s <= last; s += STEP) {
      const e = Math.min(s + 299 * HOUR, last);
      out.push({ id: 'cb-USDT-USD-' + iso(s), source: 'coinbase', series: 'U', start: s, end: e, url: cbUrl('USDT-USD', s, e) });
    }
    return out;
  };

  // ---------------- utilities ----------------
  let CRC_T = null;
  function crc32(u8) {
    if (!CRC_T) { CRC_T = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; CRC_T[n] = c >>> 0; } }
    let c = 0xFFFFFFFF; for (let i = 0; i < u8.length; i++) c = CRC_T[(c ^ u8[i]) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0;
  }
  async function sha256hex(buf) {
    const d = await crypto.subtle.digest('SHA-256', buf);
    return Array.from(new Uint8Array(d)).map(b => b.toString(16).padStart(2, '0')).join('');
  }
  async function inflateRaw(u8) {
    const ds = new DecompressionStream('deflate-raw');
    const stream = new Blob([u8]).stream().pipeThrough(ds);
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }
  P6.sha256hex = sha256hex;
  // single-member zip via the central directory; returns {name, bytes, crc_ok, method}
  async function unzipSingle(buf) {
    const u8 = new Uint8Array(buf), dv = new DataView(buf instanceof ArrayBuffer ? buf : u8.buffer);
    let eocd = -1;
    for (let i = u8.length - 22; i >= Math.max(0, u8.length - 65557); i--) if (dv.getUint32(i, true) === 0x06054b50) { eocd = i; break; }
    if (eocd < 0) throw new Error('zip: no end of central directory');
    const entries = dv.getUint16(eocd + 10, true), cdOff = dv.getUint32(eocd + 16, true);
    if (entries !== 1) throw new Error('zip: expected 1 member, found ' + entries);
    if (dv.getUint32(cdOff, true) !== 0x02014b50) throw new Error('zip: bad central directory');
    const method = dv.getUint16(cdOff + 10, true), crc = dv.getUint32(cdOff + 16, true), csize = dv.getUint32(cdOff + 20, true);
    const nlen = dv.getUint16(cdOff + 28, true), lho = dv.getUint32(cdOff + 42, true);
    const name = new TextDecoder().decode(u8.subarray(cdOff + 46, cdOff + 46 + nlen));
    if (dv.getUint32(lho, true) !== 0x04034b50) throw new Error('zip: bad local header');
    const start = lho + 30 + dv.getUint16(lho + 26, true) + dv.getUint16(lho + 28, true);
    const comp = u8.subarray(start, start + csize);
    const bytes = method === 8 ? await inflateRaw(comp) : method === 0 ? comp : null;
    if (!bytes) throw new Error('zip: unsupported method ' + method);
    return { name, bytes, crc_ok: crc32(bytes) === crc, method };
  }
  P6.unzipSingle = unzipSingle;

  // ---------------- parsing (pure) ----------------
  const monthStart = ym => Date.UTC(+ym.slice(0, 4), +ym.slice(5, 7) - 1, 1) / 1000;
  function nextMonth(ym) { let y = +ym.slice(0, 4), m = +ym.slice(5, 7) + 1; if (m > 12) { m = 1; y += 1; } return y + '-' + String(m).padStart(2, '0'); }
  P6.parseBinanceCsv = function (text, ym) {
    const rows = [], problems = [], t0 = monthStart(ym), t1 = monthStart(nextMonth(ym));
    for (const line of text.split(/\r?\n/)) {
      if (!line.trim()) continue;
      const f = line.split(',');
      if (!/^\d+$/.test(f[0])) { if (rows.length === 0) continue; problems.push('non-numeric open_time in ' + ym); continue; }
      const raw = Number(f[0]);
      const t = raw >= 1e14 ? raw / 1e6 : raw >= 1e11 ? raw / 1e3 : raw;      // us (spot from 2025) or ms
      const close = Number(f[4]);
      if (!Number.isInteger(t) || t % HOUR !== 0) { problems.push('unaligned open_time ' + f[0] + ' in ' + ym); continue; }
      if (t < t0 || t >= t1) { problems.push('row outside month ' + ym + ': ' + t); continue; }
      if (!(close > 0)) { problems.push('bad close at ' + t + ' in ' + ym); continue; }
      rows.push([t, close]);
    }
    return { rows, problems };
  };
  P6.parseCoinbaseJson = function (text, start, end) {
    const rows = [], problems = []; let arr;
    try { arr = JSON.parse(text); } catch (e) { return { rows, problems: ['unparseable JSON ' + start] }; }
    if (!Array.isArray(arr)) return { rows, problems: ['not an array ' + start] };
    for (const c of arr) {
      if (!Array.isArray(c) || c.length < 6 || !c.every(v => typeof v === 'number' && isFinite(v))) { problems.push('bad candle shape ' + start); continue; }
      const t = c[0], close = c[4];
      if (!Number.isInteger(t) || t % HOUR !== 0 || t < start || t > end) { problems.push('candle time outside window ' + t); continue; }
      if (!(close > 0)) { problems.push('bad close ' + t); continue; }
      rows.push([t, close]);
    }
    return { rows, problems };
  };
  // parsed: list of {series, rows}; returns {S: {C,B,U,X}, problems, discarded, dup_identical}
  P6.buildSeries = function (parsed) {
    const S = {}; for (const k of ['C', 'B', 'U', 'X']) S[k] = new Float64Array(N).fill(NaN);
    const problems = [], discarded = { C: 0, B: 0, U: 0, X: 0 }; let dupIdentical = 0;
    for (const p of parsed) {
      for (const [t, v] of p.rows) {
        const i = (t - T0) / HOUR;
        if (i < 0 || i >= N) { discarded[p.series] += 1; continue; }   // outside the grid: dropped unread
        const a = S[p.series];
        if (!Number.isNaN(a[i])) { if (a[i] === v) dupIdentical += 1; else problems.push('conflicting duplicate ' + p.series + ' ' + t); continue; }
        a[i] = v;
      }
    }
    return { S, problems, discarded, dup_identical: dupIdentical };
  };

  // ---------------- derived series, gates (pure; no outcome) ----------------
  function quantileNR(vals, q) { const v = Float64Array.from(vals).sort(); if (!v.length) return NaN; return v[Math.max(0, Math.ceil(q * v.length) - 1)]; }
  function median(vals) { const v = Float64Array.from(vals).sort(), n = v.length; if (!n) return NaN; return n % 2 ? v[(n - 1) / 2] : (v[n / 2 - 1] + v[n / 2]) / 2; }
  P6.quantileNR = quantileNR; P6.median = median;
  P6.derive = function (S) {
    const { C, B, U, X } = S;
    const P = new Float64Array(N).fill(NaN), L = new Float64Array(N).fill(NaN), K = new Float64Array(N).fill(NaN), Z = new Float64Array(N).fill(NaN);
    const cnt = { u_present: 0, u_out: 0, cbu: 0, big_p: 0, usable: 0 };
    for (let i = 0; i < N; i++) {
      const c = C[i], b = B[i], u = U[i], x = X[i];
      const uPresent = u > 0, uIn = uPresent && u >= 0.97 && u <= 1.03;
      if (uPresent) { cnt.u_present += 1; if (!uIn) cnt.u_out += 1; }
      if (c > 0) K[i] = Math.log(c);
      if (x > 0 && uIn) Z[i] = Math.log(x * u);
      if (c > 0 && b > 0 && uIn) {
        cnt.cbu += 1;
        const p = Math.log(c) - Math.log(b * u);
        if (Math.abs(p) <= 0.03) { P[i] = p; L[i] = 0.5 * (Math.log(c) + Math.log(b * u)); cnt.usable += 1; } else cnt.big_p += 1;
      }
    }
    const A = new Float64Array(N).fill(NaN), win = [];
    for (let i = 0; i < N; i++) {
      if (i >= 168 && !Number.isNaN(P[i])) {
        win.length = 0; for (let j = i - 168; j < i; j++) if (!Number.isNaN(P[j])) win.push(P[j]);
        if (win.length >= 120) A[i] = P[i] - median(win);
      }
    }
    const lag = (arr, i, k) => (i - k >= 0 ? arr[i] - arr[i - k] : NaN);
    const m1 = new Float64Array(N), m24 = new Float64Array(N), b1 = new Float64Array(N), b24 = new Float64Array(N);
    for (let i = 0; i < N; i++) { m1[i] = lag(L, i, 1); m24[i] = lag(L, i, 24); b1[i] = lag(Z, i, 1); b24[i] = lag(Z, i, 24); }
    return { P, L, K, Z, A, m1, m24, b1, b24, cnt };
  };
  P6.gates = function (D, retrieval, parse) {
    const g = {};
    g.G1 = { pass: !!(retrieval && retrieval.complete && !retrieval.stopped && retrieval.all200 && !(parse.problems_retrieval || []).length), detail: retrieval };
    g.G2 = { pass: parse.problems.length === 0, problems: parse.problems.slice(0, 20), n_problems: parse.problems.length, discarded_outside_grid: parse.discarded, dup_identical: parse.dup_identical };
    let ev = 0, evd = 0, tr = 0, trd = 0;
    for (let i = IDX.eval0; i <= N - 26; i++) { ev += 1; if (!Number.isNaN(D.P[i])) evd += 1; }
    for (let i = IDX.train0; i < IDX.eval0; i++) { tr += 1; if (!Number.isNaN(D.P[i])) trd += 1; }
    g.G3 = { pass: evd / ev >= 0.95 && trd / tr >= 0.90, eval_defined: evd, eval_hours: ev, train_defined: trd, train_hours: tr };
    g.G4 = { pass: D.cnt.u_present > 0 && (D.cnt.u_present - D.cnt.u_out) / D.cnt.u_present >= 0.99, u_present: D.cnt.u_present, u_out_of_range: D.cnt.u_out };
    g.G5 = { pass: D.cnt.cbu > 0 && D.cnt.big_p / D.cnt.cbu <= 0.005, hours_cbu: D.cnt.cbu, abs_p_over_300bps: D.cnt.big_p };
    g.pass = g.G1.pass && g.G2.pass && g.G3.pass && g.G4.pass && g.G5.pass;
    return g;
  };

  // ---------------- analysis (only after gates pass) ----------------
  function mulberry32(a) {
    return function () { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  P6.mulberry32 = mulberry32;
  function solve(Ain, bin) {     // Gaussian elimination, partial pivoting
    const n = bin.length, A = Ain.map(r => r.slice()), b = bin.slice();
    for (let c = 0; c < n; c++) {
      let p = c; for (let r = c + 1; r < n; r++) if (Math.abs(A[r][c]) > Math.abs(A[p][c])) p = r;
      [A[c], A[p]] = [A[p], A[c]]; [b[c], b[p]] = [b[p], b[c]];
      for (let r = c + 1; r < n; r++) { const f = A[r][c] / A[c][c]; for (let k = c; k < n; k++) A[r][k] -= f * A[c][k]; b[r] -= f * b[c]; }
    }
    const x = new Array(n).fill(0);
    for (let r = n - 1; r >= 0; r--) { let s = b[r]; for (let k = r + 1; k < n; k++) s -= A[r][k] * x[k]; x[r] = s / A[r][r]; }
    return x;
  }
  const monthIndex = i => { const d = new Date((T0 + i * HOUR) * 1000); return (d.getUTCFullYear() - 2025) * 12 + d.getUTCMonth() - 10; }; // 2025-11 -> 0
  P6.monthIndex = monthIndex;
  const mean = a => (a.length ? a.reduce((s, v) => s + v, 0) / a.length : NaN);
  const finite = a => a.filter(v => Number.isFinite(v));

  P6.analyze = function (D) {
    const { P, L, K, A, m1, m24, b1, b24 } = D, R = {};
    // training (signal-side only)
    const trA = [], trM = [], trB = [];
    for (let i = IDX.train0; i < IDX.eval0; i++) { if (!Number.isNaN(A[i])) trA.push(A[i]); if (!Number.isNaN(m24[i])) trM.push(m24[i]); if (!Number.isNaN(b24[i])) trB.push(b24[i]); }
    const tau = quantileNR(trA, 0.95), medA = median(trA), madA = 1.4826 * median(trA.map(v => Math.abs(v - medA)));
    const qm = quantileNR(trM, 0.95), qb = quantileNR(trB, 0.95);
    R.training = { n_a: trA.length, tau_bps: tau * 1e4, a_median_bps: medA * 1e4, a_robust_scale_bps: madA * 1e4, q95_m24_bps: qm * 1e4, q95_b24_bps: qb * 1e4, n_m24: trM.length, n_b24: trB.length };
    const sig = i => P[i] > 0 && A[i] >= tau;
    function runRule(cond, lag) {
      const trades = []; let next = IDX.eval0, skipped = 0, fired = 0;
      const lastD = N - 1 - (lag + 24);
      for (let i = IDX.eval0; i <= lastD; i++) {
        if (i < next || !cond(i)) continue;
        fired += 1;
        const e = i + lag, x = i + lag + 24;
        if (Number.isNaN(L[e]) || Number.isNaN(L[x]) || Number.isNaN(K[e]) || Number.isNaN(K[x])) { skipped += 1; continue; }
        trades.push({ i, e, x, rc: L[x] - L[e], rk: K[x] - K[e] });
        next = x;
      }
      return { trades, skipped, fired };
    }
    // control benchmark f (evaluation hours, overlapping; no premium)
    const lastBase = N - 1 - 25, XtX = Array.from({ length: 8 }, () => new Array(8).fill(0)), Xty = new Array(8).fill(0);
    const hodSum = new Array(24).fill(0), hodN = new Array(24).fill(0); let nReg = 0;
    const rowOf = i => { const blk = Math.floor((i % 24) / 6); return [1, m1[i], m24[i], b1[i], b24[i], blk === 1 ? 1 : 0, blk === 2 ? 1 : 0, blk === 3 ? 1 : 0]; };
    for (let i = IDX.eval0; i <= lastBase; i++) {
      const y = L[i + 25] - L[i + 1];
      if (Number.isNaN(y)) continue;
      hodSum[i % 24] += y; hodN[i % 24] += 1;
      const r = rowOf(i); if (r.some(v => Number.isNaN(v))) continue;
      nReg += 1; for (let a = 0; a < 8; a++) { Xty[a] += r[a] * y; for (let b = 0; b < 8; b++) XtX[a][b] += r[a] * r[b]; }
    }
    const beta = solve(XtX, Xty), hodMean = hodSum.map((s, h) => (hodN[h] ? s / hodN[h] : NaN));
    R.benchmark = { n_hours: nReg, beta, names: ['const', 'm1', 'm24', 'b1', 'b24', 'tod06_11', 'tod12_17', 'tod18_23'], hod_mean_rc_bps: hodMean.map(v => v * 1e4), hod_n: hodN };
    const fOf = i => { const r = rowOf(i); return r.some(v => Number.isNaN(v)) ? NaN : r.reduce((s, v, k) => s + v * beta[k], 0); };
    // primary, delay and baselines
    const prim = runRule(sig, 1), del = runRule(sig, 2), bm = runRule(i => m24[i] >= qm, 1), bb = runRule(i => b24[i] >= qb, 1);
    const c1 = Math.log(1 - P6.COST.S1), c3 = Math.log(1 - P6.COST.S3);
    const T = prim.trades.map(t => Object.assign(t, { month: monthIndex(t.i), e_x: t.rc - fOf(t.i), b3: hodMean[t.i % 24], netS1: t.rk + 2 * c1, netS3: t.rk + 2 * c3 }));
    const eVals = finite(T.map(t => t.e_x));
    // bootstrap: identical month draws for every statistic
    const rand = mulberry32(P6.BOOT.seed), draws = new Uint8Array(P6.BOOT.reps * 12);
    for (let k = 0; k < draws.length; k++) draws[k] = Math.floor(rand() * 12);
    function boot(get) {
      const sum = new Array(12).fill(0), n = new Array(12).fill(0);
      for (const t of T) { const v = get(t); if (Number.isFinite(v) && t.month >= 0 && t.month < 12) { sum[t.month] += v; n[t.month] += 1; } }
      const reps = []; let dropped = 0;
      for (let r = 0; r < P6.BOOT.reps; r++) {
        let s = 0, c = 0; for (let k = 0; k < 12; k++) { const m = draws[r * 12 + k]; s += sum[m]; c += n[m]; }
        if (c === 0) dropped += 1; else reps.push(s / c);
      }
      reps.sort((a, b) => a - b);
      const q = p => (reps.length ? reps[Math.floor(p * (reps.length - 1) + 0.5)] : NaN);
      return { lo: q(0.025), hi: q(0.975), dropped };
    }
    const bE = boot(t => t.e_x), bS1 = boot(t => t.netS1), bRc = boot(t => t.rc), bRk = boot(t => t.rk);
    const half = h => finite(T.filter(t => (h === 1 ? t.i < IDX.half2 : t.i >= IDX.half2)).map(t => t.e_x));
    const eSorted = eVals.slice().sort((a, b) => b - a), eNoTop5 = eSorted.slice(5);
    const S = {
      n_trades: T.length, signals_fired: prim.fired, signals_skipped_missing_data: prim.skipped, n_e: eVals.length,
      mean_rc_bps: mean(T.map(t => t.rc)) * 1e4, mean_rk_bps: mean(T.map(t => t.rk)) * 1e4, mean_e_bps: mean(eVals) * 1e4,
      mean_netS1_bps: mean(T.map(t => t.netS1)) * 1e4, mean_netS3_bps: mean(T.map(t => t.netS3)) * 1e4,
      ci_e_bps: [bE.lo * 1e4, bE.hi * 1e4], ci_netS1_bps: [bS1.lo * 1e4, bS1.hi * 1e4], ci_rc_bps: [bRc.lo * 1e4, bRc.hi * 1e4], ci_rk_bps: [bRk.lo * 1e4, bRk.hi * 1e4],
      boot_dropped: bE.dropped, mean_e_half1_bps: mean(half(1)) * 1e4, mean_e_half2_bps: mean(half(2)) * 1e4, n_half1: half(1).length, n_half2: half(2).length,
      mean_e_without_top5_bps: mean(eNoTop5) * 1e4, mean_b3_bps: mean(finite(T.map(t => t.b3))) * 1e4,
      delay: { n_trades: del.trades.length, mean_netS1_bps: mean(del.trades.map(t => t.rk + 2 * c1)) * 1e4, mean_rc_bps: mean(del.trades.map(t => t.rc)) * 1e4 },
      B1_momentum: { n_trades: bm.trades.length, mean_rc_bps: mean(bm.trades.map(t => t.rc)) * 1e4, mean_rk_bps: mean(bm.trades.map(t => t.rk)) * 1e4 },
      B2_btc: { n_trades: bb.trades.length, mean_rc_bps: mean(bb.trades.map(t => t.rc)) * 1e4, mean_rk_bps: mean(bb.trades.map(t => t.rk)) * 1e4 },
      trades_per_month: T.length / 12, breakeven_cost_per_side_bps: mean(T.map(t => t.rk)) * 1e4 / 2
    };
    R.stats = S;
    const C = {
      C1_sample: S.n_trades >= 30,
      C2_incremental: S.mean_e_bps > 0 && S.ci_e_bps[0] > 0,
      C3_economic_S1: S.mean_netS1_bps > 0 && S.ci_netS1_bps[0] > 0,
      C4_beats_naive: S.mean_rc_bps > S.B1_momentum.mean_rc_bps && S.mean_rc_bps > S.B2_btc.mean_rc_bps,
      C5_both_halves: S.mean_e_half1_bps > 0 && S.mean_e_half2_bps > 0,
      C6_delay: S.delay.mean_netS1_bps > 0,
      C7_not_outlier: S.mean_e_without_top5_bps > 0
    };
    for (const k of Object.keys(C)) if (C[k] !== true) C[k] = false;     // NaN comparisons count as failures
    R.criteria = C;
    R.decision = !C.C1_sample ? 'INCOMPLETE' : Object.values(C).every(v => v) ? 'SUPPORTED-PROVISIONAL' : 'NOT SUPPORTED';
    // cash simulations (conditional PnL on Coinbase closes)
    function cash(E0, costOf) {
      let E = E0, peak = E0, mdd = 0, notional = 0, costSum = 0, fills = 0; const hist = [];
      for (const t of T) {
        const tIn = T0 + (t.e + 1) * HOUR, tOut = T0 + (t.x + 1) * HOUR;
        const cIn = costOf(hist, tIn), Ein = E; hist.push([tIn, Ein]); notional += Ein; costSum += cIn; fills += 1;
        const V = Ein * (1 - cIn) * Math.exp(t.rk);
        const cOut = costOf(hist, tOut); hist.push([tOut, V]); notional += V; costSum += cOut; fills += 1;
        E = V * (1 - cOut); peak = Math.max(peak, E); mdd = Math.min(mdd, E / peak - 1);
      }
      return { final: E, total_return: E / E0 - 1, max_drawdown: mdd, trades: T.length, notional, mean_cost_per_side_bps: fills ? costSum / fills * 1e4 : NaN };
    }
    const flat = c => () => c;
    const kraken = (hist, t) => { let v = 0; for (const [tf, n] of hist) if (tf > t - 30 * 86400 && tf < t) v += n; let fee = P6.COST.kraken_taker[0][1]; for (const [th, f] of P6.COST.kraken_taker) if (v >= th) fee = f; return fee + P6.COST.kraken_book; };
    R.cash = {};
    for (const E0 of [1000, 10000]) R.cash['usd_' + E0] = { S0: cash(E0, flat(0)), S1: cash(E0, flat(P6.COST.S1)), S2_kraken: cash(E0, kraken), S3: cash(E0, flat(P6.COST.S3)) };
    R.trades = T.map(t => ({ i: t.i, e: t.e, x: t.x, month: t.month, p_bps: P[t.i] * 1e4, a_bps: A[t.i] * 1e4, rc_bps: t.rc * 1e4, rk_bps: t.rk * 1e4, e_bps: t.e_x * 1e4,
                              m1_bps: m1[t.i] * 1e4, m24_bps: m24[t.i] * 1e4, b1_bps: b1[t.i] * 1e4, b24_bps: b24[t.i] * 1e4, hod: t.i % 24 }));
    R.baseline_trades = { B1: bm.trades.map(t => [t.i, t.rc * 1e4]), B2: bb.trades.map(t => [t.i, t.rc * 1e4]), delay: del.trades.map(t => [t.i, t.rk * 1e4]) };
    return R;
  };

  // distribution summary of signal-side quantities (no outcome)
  P6.describe = function (D) {
    const qs = [0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99], out = {};
    for (const [name, i0, i1] of [['train', IDX.train0, IDX.eval0 - 1], ['eval', IDX.eval0, N - 26]]) {
      const p = [], a = []; let pos = 0;
      for (let i = i0; i <= i1; i++) { if (!Number.isNaN(D.P[i])) { p.push(D.P[i]); if (D.P[i] > 0) pos += 1; } if (!Number.isNaN(D.A[i])) a.push(D.A[i]); }
      out[name] = { n_p: p.length, share_p_positive: pos / p.length, p_q_bps: qs.map(q => quantileNR(p, q) * 1e4), n_a: a.length, a_q_bps: qs.map(q => quantileNR(a, q) * 1e4) };
    }
    return out;
  };
  // canonical digest of the aligned hourly inputs (for replay identity)
  P6.digest = async function (S) {
    const f = v => (Number.isNaN(v) ? '' : String(v));
    let s = ''; for (let i = 0; i < N; i++) s += i + ',' + f(S.C[i]) + ',' + f(S.B[i]) + ',' + f(S.U[i]) + ',' + f(S.X[i]) + '\n';
    return sha256hex(new TextEncoder().encode(s));
  };

  // ---------------- browser-only retrieval ----------------
  P6.state = { receipts: [], bodies: {}, stopped: null, t_first: null, last_start: null };
  P6.fetchNext = async function (maxCount) {
    const M = P6.manifest(), S = P6.state; let done = 0;
    const sleep = ms => new Promise(r => setTimeout(r, ms));
    while (done < maxCount && S.receipts.length < M.length && !S.stopped) {
      const item = M[S.receipts.length];
      if (S.receipts.length + 1 > P6.CAPS.requests) { S.stopped = 'REQUEST_CAP'; break; }
      if (S.t_first !== null && (Date.now() - S.t_first) / 1000 > P6.CAPS.seconds) { S.stopped = 'TIME_CAP'; break; }
      const tot = S.receipts.reduce((a, r) => a + (r.bytes || 0), 0);
      if (tot > P6.CAPS.bytes) { S.stopped = 'BYTE_CAP'; break; }
      const src = S.receipts.filter(r => r.source === item.source), cap = P6.CAPS.per_source[item.source];
      if (src.length + 1 > cap.requests || src.reduce((a, r) => a + (r.bytes || 0), 0) > cap.bytes) { S.stopped = 'SOURCE_CAP_' + item.source; break; }
      if (S.last_start !== null) while (Date.now() - S.last_start < P6.CAPS.spacing_ms) await sleep(50);
      const rec = { i: S.receipts.length, id: item.id, source: item.source, url: item.url, t_start: new Date().toISOString() };
      S.last_start = Date.now(); if (S.t_first === null) S.t_first = S.last_start;
      try {
        const resp = await fetch(item.url, { cache: 'no-store', credentials: 'omit', redirect: 'error' });
        rec.status = resp.status; rec.last_modified = resp.headers.get('last-modified'); rec.date = resp.headers.get('date');
        const buf = await resp.arrayBuffer();
        rec.bytes = buf.byteLength; rec.sha256 = await sha256hex(buf); rec.t_end = new Date().toISOString();
        if (resp.status !== 200) S.stopped = 'HTTP_' + resp.status + '_' + item.id; else S.bodies[item.id] = buf;
      } catch (e) { rec.error = String(e).slice(0, 200); rec.t_end = new Date().toISOString(); S.stopped = 'TRANSPORT_' + item.id; }
      S.receipts.push(rec); done += 1;
    }
    return { done, total: S.receipts.length, planned: M.length, stopped: S.stopped, bytes: S.receipts.reduce((a, r) => a + (r.bytes || 0), 0) };
  };
  // parse everything in memory; returns {parsed, parse, retrieval}
  P6.parseAll = async function (bodies, receipts) {
    const M = P6.manifest(), parsed = [], problems = [], zipInfo = [];
    for (const item of M) {
      const buf = bodies[item.id];
      if (!buf) { problems.push('missing body ' + item.id); continue; }
      try {
        if (item.source === 'binance') {
          const z = await unzipSingle(buf);
          zipInfo.push({ id: item.id, member: z.name, crc_ok: z.crc_ok, csv_sha256: await sha256hex(z.bytes), csv_bytes: z.bytes.length });
          if (!z.crc_ok) problems.push('CRC mismatch ' + item.id);
          const r = P6.parseBinanceCsv(new TextDecoder().decode(z.bytes), item.ym);
          problems.push(...r.problems); parsed.push({ series: item.series, rows: r.rows, id: item.id });
        } else {
          const r = P6.parseCoinbaseJson(new TextDecoder().decode(new Uint8Array(buf)), item.start, item.end);
          problems.push(...r.problems); parsed.push({ series: item.series, rows: r.rows, id: item.id });
        }
      } catch (e) { problems.push('parse error ' + item.id + ': ' + String(e).slice(0, 120)); }
    }
    const built = P6.buildSeries(parsed);
    const allProblems = problems.concat(built.problems);
    const rec = receipts || [];
    const retrieval = { complete: rec.length === M.length, stopped: P6.state.stopped, all200: rec.length === M.length && rec.every(r => r.status === 200 && !r.error),
                        requests: rec.length, bytes: rec.reduce((a, r) => a + (r.bytes || 0), 0) };
    const g6 = M.filter(m => m.series === 'C').map(m => { const r = rec.find(x => x.id === m.id); return { k: m.k, match: !!(r && r.sha256 === LOCAL_SOL_SHA[String(m.k)]) }; });
    return { built, parse: { problems: allProblems, discarded: built.discarded, dup_identical: built.dup_identical }, retrieval, zipInfo,
             G6: { compared: g6.length, matches: g6.filter(x => x.match).length, mismatched_k: g6.filter(x => !x.match).map(x => x.k) },
             rows_per_series: { C: parsed.filter(p => p.series === 'C').reduce((a, p) => a + p.rows.length, 0), B: parsed.filter(p => p.series === 'B').reduce((a, p) => a + p.rows.length, 0),
                                U: parsed.filter(p => p.series === 'U').reduce((a, p) => a + p.rows.length, 0), X: parsed.filter(p => p.series === 'X').reduce((a, p) => a + p.rows.length, 0) } };
  };
  // the one frozen run: gates first, outcomes only if every gate G1-G5 passes
  P6.run = async function () {
    const pa = await P6.parseAll(P6.state.bodies, P6.state.receipts);
    const D = P6.derive(pa.built.S), gates = P6.gates(D, pa.retrieval, pa.parse);
    const out = { version: P6.VERSION, gates, G6: pa.G6, zip: pa.zipInfo, rows_per_series: pa.rows_per_series, digest: await P6.digest(pa.built.S), describe: P6.describe(D) };
    if (!gates.pass) { out.decision = 'DATA GATE'; return out; }
    const R = P6.analyze(D); Object.assign(out, R);
    const S = pa.built.S;
    out.trade_prices = R.trades.map(t => [t.i, S.C[t.i], S.B[t.i], S.U[t.i], S.C[t.e], S.B[t.e], S.U[t.e], S.C[t.x], S.B[t.x], S.U[t.x]]);
    return out;
  };

  root.P6 = P6;
  if (typeof module !== 'undefined' && module.exports) module.exports = P6;
})(typeof window !== 'undefined' ? window : globalThis);

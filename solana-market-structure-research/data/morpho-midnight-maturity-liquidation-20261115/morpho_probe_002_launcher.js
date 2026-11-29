async function MORPL2(expW, expL, Wfn) {
  // Starts the probe 002 worker once, only if both function hashes match the frozen values and the page preflight passes.
  const W = window;
  const hx = (b) => Array.from(new Uint8Array(b)).map((x) => x.toString(16).padStart(2, '0')).join('');
  const sha = async (s) => hx(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)));
  if (W.__morpho002) return { refused: 'probe 002 state already exists' };
  const wsrc = Wfn.toString(), ws = await sha(wsrc), ls = await sha(MORPL2.toString());
  if (ws !== expW || ls !== expL) return { refused: 'hash mismatch', worker_sha256: ws, launcher_sha256: ls };
  const all = W.__lstrec005_all || {};
  const live = Object.values(all).filter((o) => o && !(o.lastStatus && o.lastStatus.final) && Date.now() - o.lastHb < 180000);
  if (live.length !== 1) return { refused: 'need exactly one live LST instance', live: live.length };
  if (W.__raypilot002 && !W.__raypilot002.done) return { refused: 'RAY pilot 002 is not finished' };
  if (W.__morpho001 && !W.__morpho001.done) return { refused: 'probe 001 is not finished' };
  const st = { created_ms: Date.now(), worker_sha256: ws, launcher_sha256: ls, lst_instance: live[0].id, last: null, done: null, enc: null, meta: null, error: null, refused: null };
  const w = new Worker(URL.createObjectURL(new Blob(['(' + wsrc + ')()'], { type: 'text/javascript' })));
  w.onmessage = (e) => {
    const m = (e && e.data) || {};
    if (m.type === 'progress') st.last = m;
    else if (m.type === 'done') { st.done = m.summary; st.enc = m.enc; st.meta = { gz_bytes: m.gz_bytes, gz_sha256: m.gz_sha256, raw_sha256: m.raw_sha256 }; }
    else if (m.type === 'refused') st.refused = m.reason;
    else if (m.type === 'final_error') st.error = m.error;
  };
  w.onerror = (e) => { st.error = String((e && e.message) || e); };
  st.status = () => Object.assign({}, st.done || st.last || {}, { done: !!st.done, error: st.error, refused: st.refused, lst_instance: st.lst_instance, worker_sha256: st.worker_sha256 });
  st.exportPart = async (k) => {
    if (!st.enc) return 'MORP2NOTREADY';
    const PART = 249000, n = Math.ceil(st.enc.length / PART);
    if (!(k >= 0 && k < n)) return 'MORP2BADPART ' + n;
    const part = st.enc.slice(k * PART, (k + 1) * PART), ps = await sha(part);
    const pad = part.length < 90000 ? 'x'.repeat(90000 - part.length) : '';
    return 'MORP2 ' + k + ' ' + n + ' ' + st.meta.gz_bytes + ' ' + st.meta.gz_sha256 + ' ' + st.meta.raw_sha256 + ' ' + ps + ' ' + part.length + '|' + part + pad;
  };
  W.__morpho002 = st;
  w.postMessage({ cmd: 'start', worker_sha256: ws, launcher_sha256: ls, lst_instance: live[0].id });
  return { started: true, worker_sha256: ws, launcher_sha256: ls, lst_instance: live[0].id, at_ms: st.created_ms };
}
// Offline harness: feed synthetic bodies (files named by manifest id) through p006.js exactly as the browser run does.
// usage: node run_js_on_synthetic.js <p006.js> <synthetic dir> <out.json> [drop_id ...]
const fs = require('fs'), path = require('path');
const P6 = require(path.resolve(process.argv[2]));
const dir = process.argv[3], out = process.argv[4], drop = new Set(process.argv.slice(5));
(async () => {
  const M = P6.manifest();
  const receipts = [];
  for (const item of M) {
    const f = path.join(dir, 'bodies', item.id + (item.source === 'binance' ? '.zip' : '.json'));
    if (drop.has(item.id) || !fs.existsSync(f)) { receipts.push({ id: item.id, source: item.source, status: 404 }); continue; }
    const b = fs.readFileSync(f); const ab = b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength);
    P6.state.bodies[item.id] = ab;
    receipts.push({ id: item.id, source: item.source, status: 200, bytes: ab.byteLength, sha256: await P6.sha256hex(ab) });
  }
  P6.state.receipts = receipts;
  if (receipts.some(r => r.status !== 200)) P6.state.stopped = 'HTTP_404';
  const t = Date.now();
  const R = await P6.run();
  R.elapsed_ms = Date.now() - t;
  fs.writeFileSync(out, JSON.stringify(R, null, 1));
  console.log(JSON.stringify({ decision: R.decision, gates: Object.fromEntries(Object.entries(R.gates).map(([k, v]) => [k, v.pass === undefined ? v : v.pass])), n_trades: R.stats && R.stats.n_trades, elapsed_ms: R.elapsed_ms }));
})().catch(e => { console.error(e); process.exit(1); });

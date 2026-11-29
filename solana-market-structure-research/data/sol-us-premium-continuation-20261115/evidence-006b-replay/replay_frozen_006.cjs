#!/usr/bin/env node
'use strict';

const fs = require('node:fs');
const path = require('node:path');
const { createHash } = require('node:crypto');

const study = path.dirname(__dirname);
const outArg = process.argv.indexOf('--out-dir');
const output = outArg < 0 ? __dirname : path.resolve(process.argv[outArg + 1]);
fs.mkdirSync(output, { recursive: true });
const plan = JSON.parse(fs.readFileSync(path.join(__dirname, 'replay-plan.json'), 'utf8'));
const originalFreezeHash = '827092d18dc0607ba13b1b03a1e127e30e692dfd71f133b009c1885fde57bcab';
const sha = bytes => createHash('sha256').update(bytes).digest('hex');
const readJson = file => JSON.parse(fs.readFileSync(path.join(study, file), 'utf8'));
const write = (name, bytes) => fs.writeFileSync(path.join(output, name), bytes, { flag: 'wx' });
const writeJson = (name, value) => write(name, JSON.stringify(value, null, 2) + '\n');
const requireTrue = (condition, message) => { if (!condition) throw new Error(message); };
let fetchCalls = 0;
globalThis.fetch = async () => { fetchCalls += 1; throw new Error('Network is disabled in the offline replay'); };

async function main() {
  const freezeBytes = fs.readFileSync(path.join(study, 'protocol-006.frozen'));
  requireTrue(sha(freezeBytes) === originalFreezeHash, 'Original freeze record changed');
  const frozen = [...freezeBytes.toString('utf8').matchAll(/^([0-9a-f]{64})  (.+)$/gm)];
  requireTrue(frozen.length === 8, 'Expected exactly eight original freeze pins');
  const sourcePins = frozen.map(([, expected, file]) => {
    const actual = sha(fs.readFileSync(path.join(study, file)));
    requireTrue(actual === expected, 'Frozen source mismatch: ' + file);
    return { file, sha256: actual };
  });

  const P6 = require(path.join(study, 'p006.js'));
  const generated = P6.manifest();
  const declared = readJson('protocol-006-manifest.json').requests;
  requireTrue(generated.length === 119 && declared.length === 119, 'Manifest length mismatch');
  generated.forEach((item, i) => {
    for (const key of ['id', 'source', 'series', 'url']) {
      requireTrue(item[key] === declared[i][key], `Manifest mismatch at ${i}: ${key}`);
    }
  });
  const originalReceipts = fs.readFileSync(path.join(study, 'run/receipts-001.txt'), 'utf8')
    .split(/\r?\n/).filter(line => line && !line.startsWith('#')).map(line => {
      const fields = line.split(/\s+/);
      return { i: Number(fields[0]), status: Number(fields[1]), bytes: Number(fields[2]), sha256: fields[3], last_modified: fields[4] };
    });
  requireTrue(originalReceipts.length === 119, 'Original receipt length mismatch');
  originalReceipts.forEach((receipt, i) => requireTrue(receipt.i === i && receipt.status === 200, 'Original receipt index or status mismatch'));

  const locations = new Map();
  const cManifest = readJson('evidence-006a/coinbase-sol-usd-bodies/bodies-manifest.json');
  for (const row of cManifest.bodies) {
    requireTrue(!locations.has(row.i), 'Duplicate C mapping');
    locations.set(row.i, { id: row.id, url: row.url, origin: '006a offline reconstruction', file: 'evidence-006a/coinbase-sol-usd-bodies/' + row.id + '.json' });
  }
  const recoveryStop = readJson('evidence-006b/STOPPED.json');
  requireTrue(recoveryStop.reason === 'COMPLETED' && recoveryStop.accepted === 76 && recoveryStop.reads === 76, 'Recovery did not complete exactly 76 reads');
  const recovered = fs.readFileSync(path.join(study, 'evidence-006b/new-receipts.ndjson'), 'utf8')
    .split(/\r?\n/).filter(Boolean).map(line => JSON.parse(line));
  requireTrue(recovered.length === 76, 'Recovery receipt length mismatch');
  for (const row of recovered) {
    requireTrue(row.accepted === true && row.eof === true && row.status === 200, 'Recovery receipt not accepted');
    requireTrue(!locations.has(row.original_index), 'Duplicate recovered mapping');
    locations.set(row.original_index, { id: row.id, url: row.url, origin: '006b byte-identical re-fetch', file: 'evidence-006b/' + row.body_file });
  }
  requireTrue(locations.size === 119, 'Body mappings do not cover all original requests');

  const bodies = {};
  const receipts = [];
  const inputFiles = generated.map((item, i) => {
    const location = locations.get(i);
    requireTrue(location && location.id === item.id && location.url === item.url, 'Body mapping mismatch at ' + i);
    const filename = path.resolve(study, location.file);
    requireTrue(filename.startsWith(study + path.sep), 'Body path outside the study');
    const bytes = fs.readFileSync(filename);
    const original = originalReceipts[i];
    const digest = sha(bytes);
    requireTrue(bytes.length === original.bytes && digest === original.sha256, 'Original body fingerprint mismatch at ' + i);
    bodies[item.id] = bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength);
    receipts.push({ ...original, id: item.id });
    return { i, id: item.id, series: item.series, file: location.file, bytes: bytes.length, sha256: digest, origin: location.origin };
  });

  const parsed = await P6.parseAll(bodies, receipts);
  requireTrue(parsed.parse.problems.length === 0, 'Frozen parser reported problems');
  const S = parsed.built.S;
  const inputDigest = await P6.digest(S);
  const expectedDigest = plan.required_input_digest_before_analysis;
  writeJson('input-audit.json', {
    scope: 'Raw byte identity and frozen parsing only; this file is written before feature derivation and analysis',
    original_freeze_sha256: originalFreezeHash,
    original_source_pins: sourcePins,
    matched_bodies: inputFiles.length,
    total_body_bytes: inputFiles.reduce((total, file) => total + file.bytes, 0),
    files: inputFiles,
    parser_problems: parsed.parse.problems,
    zip_crc_all_pass: parsed.zipInfo.length === 34 && parsed.zipInfo.every(zip => zip.crc_ok),
    rows_per_series: parsed.rows_per_series,
    canonical_input_digest: inputDigest,
    expected_input_digest: expectedDigest,
    canonical_input_digest_matches: inputDigest === expectedDigest,
    original_per_request_times_restored: false,
    network_fetch_calls: fetchCalls,
  });
  requireTrue(inputDigest === expectedDigest, 'Canonical input digest mismatch; analysis is forbidden');

  let canonicalCsv = '';
  const field = value => Number.isNaN(value) ? '' : String(value);
  for (let i = 0; i < P6.CONST.N; i += 1) {
    canonicalCsv += [String(i), ...['C', 'B', 'U', 'X'].map(key => field(S[key][i]))].join(',') + '\n';
  }
  requireTrue(sha(Buffer.from(canonicalCsv)) === inputDigest, 'CSV data lines differ from the frozen canonical digest');
  const csv = 'i,C,B,U,X\n' + canonicalCsv;
  write('aligned-hourly.csv', csv);
  writeJson('aligned-hourly.schema.json', {
    header: ['i', 'C', 'B', 'U', 'X'],
    rows: P6.CONST.N,
    first_bucket_utc: new Date(P6.CONST.T0 * 1000).toISOString(),
    bucket_seconds: P6.CONST.HOUR,
    timestamp_definition: 'Bucket open time = T0 + 3600 * i; each close belongs to that completed bucket',
    series: { C: 'Coinbase SOL-USD close', B: 'Binance spot SOLUSDT close', U: 'Coinbase USDT-USD close', X: 'Binance spot BTCUSDT close' },
    missing_value: 'Empty CSV field, loaded as NaN; no filling',
    number_encoding: 'Unchanged JavaScript String(Number), shortest round-trip IEEE754 binary64 decimal',
    canonical_digest_definition: 'SHA256 of UTF-8 CSV data lines including their final LF, excluding the header; exactly P6.digest(S)',
    canonical_input_digest: inputDigest,
    complete_csv_sha256: sha(Buffer.from(csv)),
  });

  const D = P6.derive(S);
  const gates = P6.gates(D, parsed.retrieval, parsed.parse);
  requireTrue(gates.pass, 'Frozen data gate failed; analysis is forbidden');
  const result = { version: P6.VERSION, gates, G6: parsed.G6, zip: parsed.zipInfo, rows_per_series: parsed.rows_per_series, digest: inputDigest, describe: P6.describe(D) };
  Object.assign(result, P6.analyze(D));
  result.trade_prices = result.trades.map(trade => [trade.i, S.C[trade.i], S.B[trade.i], S.U[trade.i], S.C[trade.e], S.B[trade.e], S.U[trade.e], S.C[trade.x], S.B[trade.x], S.U[trade.x]]);
  writeJson('js-full.json', result);
  requireTrue(fetchCalls === 0, 'Unexpected network attempt');
  for (const pin of sourcePins) requireTrue(sha(fs.readFileSync(path.join(study, pin.file))) === pin.sha256, 'Frozen source changed during replay');
  writeJson('runtime-audit.json', { node: process.version, executable: process.execPath, network_fetch_calls: fetchCalls, source_files_unchanged: true, digest_checked_before_feature_derivation: true, decision: result.decision });
  console.log(JSON.stringify({ output, matched_bodies: inputFiles.length, input_digest: inputDigest, decision: result.decision, n_trades: result.trades.length, network_fetch_calls: fetchCalls }));
}

main().catch(error => {
  console.error(error.stack || String(error));
  process.exitCode = 1;
});

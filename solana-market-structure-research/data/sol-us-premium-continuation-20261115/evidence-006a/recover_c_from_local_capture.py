#!/usr/bin/env python3
"""Addendum 006a offline evidence check (no network; reads local files only; prints counts only, never raw rows).

What it checks, using the pre-existing local Coinbase SOL-USD capture (shared-coinbase-SOL-USD-1h, captured before
protocol 006 and independent of it):
  1. Byte reconstruction of the 43 protocol-006 Coinbase SOL-USD responses (receipts i=34..76) under ONE rule,
     declared here before running and not varied afterwards:
       R1: candles with start <= t <= end, newest first, each as [t,low,high,open,close,volume] using the CSV's
           literal strings, joined with ',' and no spaces, wrapped in '[' ... ']' (UTF-8, no trailing newline).
     A window counts as recovered only if both byte length and sha256 equal the original receipt.
  2. Coverage of C on the 12,432-hour grid and in the fetched windows, compared with the run's reported counts.
  3. The exported Coinbase closes at every trade's decision, entry and exit hours (576 values) against the capture.
It cannot recover Binance SOLUSDT/BTCUSDT or Coinbase USDT-USD bodies: no local copy of those exists.

usage: python3 -B -I recover_c_from_local_capture.py <study dir> <shared capture dir> <out.json>
"""
import csv, hashlib, json, os, sys

T0, N, HOUR = 1748736000, 12432, 3600
GRID0, STEP = 1706745600, 300 * HOUR


def main():
    study, cap, out = sys.argv[1], sys.argv[2], sys.argv[3]
    rec = {}
    for line in open(os.path.join(study, 'run', 'receipts-001.txt')):
        if line.startswith('#') or not line.strip(): continue
        i, status, nbytes, sha, lm = line.split()
        rec[int(i)] = {'status': int(status), 'bytes': int(nbytes), 'sha256': sha}
    man = json.load(open(os.path.join(study, 'protocol-006-manifest.json')))['requests']
    rows = {}
    with open(os.path.join(cap, 'coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv')) as f:
        for r in csv.DictReader(f): rows[int(r['hour_start_unix'])] = r
    listed = {}
    for part in ('request-list-part1.csv', 'request-list-part2.csv'):
        with open(os.path.join(cap, part)) as f:
            for r in csv.DictReader(f): listed[int(r['start_unix'])] = r['response_sha256']
    # 1. byte reconstruction under rule R1
    win = []
    for i, m in enumerate(man):
        if m['series'] != 'C': continue
        k = int(m['id'].split('-k')[1]); s = GRID0 + k * STEP; e = s + 299 * HOUR
        ts = sorted((t for t in rows if s <= t <= e), reverse=True)
        body = '[' + ','.join('[' + ','.join([str(t), rows[t]['low'], rows[t]['high'], rows[t]['open'], rows[t]['close'], rows[t]['volume']]) + ']' for t in ts) + ']'
        b = body.encode('utf-8'); h = hashlib.sha256(b).hexdigest()
        win.append({'i': i, 'k': k, 'candles': len(ts), 'bytes_match': len(b) == rec[i]['bytes'], 'sha256_match': h == rec[i]['sha256'],
                    'receipt_equals_local_list_hash': rec[i]['sha256'] == listed.get(s)})
    # 2. coverage
    grid_hours = [T0 + j * HOUR for j in range(N)]
    in_grid = sum(1 for t in grid_hours if t in rows)
    span0, span1 = GRID0 + 38 * STEP, GRID0 + 80 * STEP + 299 * HOUR
    in_windows = sum(1 for t in rows if span0 <= t <= span1)
    # 3. exported trade-hour Coinbase closes
    ex = json.load(open(os.path.join(study, 'run', 'p006-export-001.json')))
    n_cmp = n_eq = 0; missing = 0
    for row in ex['trade_prices']:
        i = row[0]; vals = {i: row[1], i + 1: row[4], i + 25: row[7]}
        for j, v in vals.items():
            t = T0 + j * HOUR; n_cmp += 1
            if t not in rows: missing += 1; continue
            if float(rows[t]['close']) == v: n_eq += 1
    rep = {'what': 'addendum 006a offline check of the C series against the pre-existing local Coinbase SOL-USD capture (no network)',
           'rule': 'R1 (declared in this script before running; not varied)',
           'byte_reconstruction': {'windows': len(win), 'bytes_and_sha256_match': sum(1 for w in win if w['bytes_match'] and w['sha256_match']),
                                   'receipt_hash_equals_local_list': sum(1 for w in win if w['receipt_equals_local_list_hash']),
                                   'unmatched_i': [w['i'] for w in win if not (w['bytes_match'] and w['sha256_match'])]},
           'coverage': {'grid_hours': N, 'grid_hours_with_C_in_capture': in_grid, 'run_reported_grid_hours_with_C': N - 10,
                        'window_hours_with_C_in_capture': in_windows, 'run_reported_C_rows_parsed': 12890},
           'trade_hour_closes': {'compared': n_cmp, 'equal': n_eq, 'missing_in_capture': missing},
           'cannot_recover': 'Binance spot SOLUSDT and BTCUSDT zips (34) and Coinbase USDT-USD responses (42): no local copy; the browser page that held them was closed',
           'inputs_sha256': {'receipts-001.txt': hashlib.sha256(open(os.path.join(study, 'run', 'receipts-001.txt'), 'rb').read()).hexdigest(),
                             'coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv': hashlib.sha256(open(os.path.join(cap, 'coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv'), 'rb').read()).hexdigest(),
                             'p006-export-001.json': hashlib.sha256(open(os.path.join(study, 'run', 'p006-export-001.json'), 'rb').read()).hexdigest()}}
    open(out, 'w').write(json.dumps(rep, indent=1, sort_keys=True) + '\n')
    print(json.dumps({k: rep[k] for k in ('byte_reconstruction', 'coverage', 'trade_hour_closes')}))


if __name__ == '__main__':
    main()

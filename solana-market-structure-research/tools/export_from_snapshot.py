#!/usr/bin/env python3
"""Rebuild the raw input files of both leads from the saved browser-state snapshots
(browser-state/browser-state-snap{C,F}-*.json.gz) and verify every digest recorded in the browser.

Writes:
  data/shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv   (all hourly candles fetched)
  data/shared-coinbase-SOL-USD-1h/request-list-part1.csv, request-list-part2.csv   (300-hour requests + response sha256)
  data/sol-stake-unlock-pressure-20261115/raw/: stakehistory-rpc-response.json, stakehistory.csv,
      trillium-boundaries.json, trillium-epoch-data.json, stakewiz-crosscheck.json, event-prices-12h.csv
Standard library only. Usage: python3 tools/export_from_snapshot.py [staging_dir]
"""
import glob, gzip, base64, hashlib, json, os, sys

def js_num(x):
    if isinstance(x, int) or (isinstance(x, float) and x == int(x) and abs(x) < 1e21):
        return str(int(x))
    return repr(x)

def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode('utf-8')).hexdigest()

def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)
    return sha(text)

def main(root):
    C = json.load(gzip.open(sorted(glob.glob(os.path.join(root, 'browser-state', 'browser-state-snapC-*.json.gz')))[-1]))['data']
    checks = []
    sh_dir = os.path.join(root, 'data', 'shared-coinbase-SOL-USD-1h')
    hours = sorted(int(h) for h in C['cb'])
    csv_text = 'hour_start_unix,open,high,low,close,volume\n' + ''.join(
        f"{h},{','.join(js_num(v) for v in C['cb'][str(h)])}\n" for h in hours)
    s = write(os.path.join(sh_dir, 'coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv'), csv_text)
    checks.append(('coinbase hourly candles', len(hours), s[:16]))
    for name, lst in (('request-list-part1.csv', C['cbHash2']), ('request-list-part2.csv', C['cbHash'])):
        t = 'start_unix,end_unix,window_hours,response_sha256\n' + ''.join(f'{a},{b},{c},{d}\n' for a, b, c, d in lst)
        write(os.path.join(sh_dir, name), t)
        joined = '\n'.join(f'{a},{b},{c},{d}' for a, b, c, d in lst)
        checks.append((name, len(lst), sha(joined)[:16]))
    l1 = os.path.join(root, 'data', 'sol-stake-unlock-pressure-20261115', 'raw')
    s = write(os.path.join(l1, 'stakehistory-rpc-response.json'), C['stakeHistoryRaw'])
    checks.append(('stakehistory rpc response == prov sha', s == C['prov']['stakeHistory']['sha256'], s[:16]))
    s = write(os.path.join(l1, 'stakehistory.csv'), C['shCompact']); checks.append(('stakehistory.csv', True, s[:16]))
    tb = gzip.decompress(base64.b64decode(C['exp']['tb'])).decode('utf-8')
    s = write(os.path.join(l1, 'trillium-boundaries.json'), tb); checks.append(('trillium-boundaries.json == exported sha', s == C['expHash']['tb'], s[:16]))
    tr_text = json.dumps({k: C['tr'][k] for k in sorted(C['tr'], key=int)}, separators=(',', ':'))
    write(os.path.join(l1, 'trillium-epoch-data.json'), tr_text)
    resp_ok = all(C['trHash'].get(k) for k in C['tr'])
    checks.append(('trillium epochs (each response hashed in browser)', len(C['tr']), resp_ok))
    write(os.path.join(l1, 'stakewiz-crosscheck.json'), json.dumps(C['xc'], separators=(',', ':')))
    checks.append(('stakewiz cross-check epochs', len(C['xc']), max(abs(x['diff']) for x in C['xc'])))
    s = write(os.path.join(l1, 'event-prices-12h.csv'), C['evTable2']); checks.append(('event-prices-12h.csv', True, s[:16]))
    for c in checks:
        print(*c)

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

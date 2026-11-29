#!/usr/bin/env python3
"""Lead 1 (protocol 001, SOL stake-unlock pressure): timing check and full recomputation from local files.

1. Entry/exit timing: for every boundary event X (epochs 574-1084) recompute the boundary time
   B = Trillium min block time of epoch X+1 and h0 = ceil((B + 600) / 3600) * 3600, then confirm that
   raw/primary-candles-1h.csv used the candle starting at h0 for entry and at h0 + 12h for exit
   (the browser price lookup falls back to h+1h or h+2h only when the candle at h is missing).
2. Candle integrity: every row of primary-candles-1h.csv equals the candle at the same hour in the
   complete hourly file ../shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv.
3. Recomputation: U = deactivating / effective from the raw StakeHistory RPC response, trailing rank
   over the previous 60 boundaries, trade rule rank >= 2/3, short SOL from h0 to h0+12h at 5 bps per side.
   Reports the log-return mean (as in results-001) and the exact arithmetic mean (as in addendum-001).
Standard library only. Usage: python3 timing_check_001.py [study_dir]
"""
import csv, json, math, os, sys

def main(study):
    raw = os.path.join(study, 'raw')
    tb = {int(k): v for k, v in json.load(open(os.path.join(raw, 'trillium-boundaries.json'))).items()}
    allc = {}
    with open(os.path.join(study, '..', 'shared-coinbase-SOL-USD-1h', 'coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv')) as f:
        rd = csv.reader(f); next(rd)
        for row in rd:
            allc[int(row[0])] = row[1:]
    prim = {}
    with open(os.path.join(raw, 'primary-candles-1h.csv')) as f:
        for r in csv.DictReader(f):
            prim[(int(r['X']), r['role'])] = r
    def expected_hour(h):
        for k in range(3):
            if h + k * 3600 in allc:
                return h + k * 3600, k
        return None, None
    n = ok_entry = ok_exit = fallbacks = mismatch_rows = 0
    bad = []
    for X in range(574, 1085):
        B = tb.get(X + 1)
        if B is None:
            continue
        n += 1
        h0 = math.ceil((B + 600) / 3600) * 3600
        e, x = prim.get((X, 'entry')), prim.get((X, 'exit12h'))
        eh, ek = expected_hour(h0)
        xh, xk = expected_hour(h0 + 12 * 3600)
        if e and int(e['hour_start_unix']) == eh:
            ok_entry += 1
        else:
            bad.append((X, 'entry', h0, e and e['hour_start_unix']))
        if x and int(x['hour_start_unix']) == xh:
            ok_exit += 1
        else:
            bad.append((X, 'exit', h0 + 43200, x and x['hour_start_unix']))
        fallbacks += (ek or 0) > 0 or (xk or 0) > 0
        for r in (e, x):
            if r and allc.get(int(r['hour_start_unix'])) != [r['open'], r['high'], r['low'], r['close'], r['volume']]:
                mismatch_rows += 1
        assert h0 - B >= 600 and h0 - B < 600 + 3600
    print(f'timing: {n} boundary events; entry at h0: {ok_entry}/{n}; exit at h0+12h: {ok_exit}/{n}; events needing a fallback hour: {fallbacks}')
    print(f'candle integrity: rows differing from the complete hourly file: {mismatch_rows}')
    if bad:
        print('timing mismatches:', bad[:10])
    # recomputation from the raw RPC response
    rpc = json.load(open(os.path.join(raw, 'stakehistory-rpc-response.json')))
    SH = {e['epoch']: e['stakeHistory'] for e in rpc['result']['value']['data']['parsed']['info']}
    ev = []
    for X in range(574, 1086):
        s = SH[X]
        B = tb.get(X + 1)
        ev.append({'X': X, 'U': s['deactivating'] / s['effective'], 'B': B,
                   'h0': math.ceil((B + 600) / 3600) * 3600 if B is not None else None})
    for i, e in enumerate(ev):
        if i < 60:
            e['rank'] = None; continue
        lt = sum(1 for j in range(i - 60, i) if ev[j]['U'] < e['U'])
        eq = sum(1 for j in range(i - 60, i) if ev[j]['U'] == e['U'])
        e['rank'] = (lt + 0.5 * eq) / 60
    sel = [e for e in ev if e['rank'] is not None and e['rank'] >= 2 / 3]
    trades = [e for e in sel if e['B'] is not None]
    lg, ar = [], []
    for e in trades:
        a = float(prim[(e['X'], 'entry')]['open']); b = float(prim[(e['X'], 'exit12h')]['open'])
        lg.append(-math.log(b / a) - 0.001); ar.append(-(b / a - 1) - 0.001)
    print(f'recomputation: {len(sel)} signals, {len(sel) - len(trades)} dropped (no boundary time yet), {len(trades)} trades')
    print(f'mean net, log-return version (results-001): {sum(lg) / len(lg) * 1e4:.4f} bps')
    print(f'mean net, exact arithmetic (addendum-001): {sum(ar) / len(ar) * 1e4:.4f} bps')
    passed = ok_entry == n and ok_exit == n and mismatch_rows == 0
    print('TIMING CHECK PASSED' if passed else 'TIMING CHECK FAILED')
    return passed

if __name__ == '__main__':
    sys.exit(0 if main(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))) else 1)

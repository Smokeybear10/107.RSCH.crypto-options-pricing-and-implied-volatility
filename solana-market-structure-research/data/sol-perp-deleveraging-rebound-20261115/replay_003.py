#!/usr/bin/env python3
"""Protocol 003 — second, independently written implementation (decision replay).

Different code paths from analysis_003.py: plain string parsing, hour-bucket lookup for the OI fallback,
brute-force trailing ranks evaluated only at hours that pass the price threshold, and a separately written
month-block bootstrap. Recomputes every decision criterion and compares with analysis-003-output.json.
Standard library only. Usage: python3 replay_003.py [study_dir]
"""
import calendar, json, math, os, sys, zipfile
ZERO_MODE = 'literal' if '--zero-oi=literal' in sys.argv else 'missing'

def ts(y, mo, d, h=0, mi=0, s=0):
    return calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0))

W0, W1 = ts(2022, 1, 1), ts(2026, 10, 31)
C_BASE, C_STRESS = 0.004, 0.009

class Mulberry:
    def __init__(self, seed):
        self.s = seed % 2**32
    def next(self):
        self.s = (self.s + 0x6D2B79F5) % 2**32
        z = self.s
        z = ((z ^ (z >> 15)) * (z | 1)) % 2**32
        z = (z + ((z ^ (z >> 7)) * (z | 61)) % 2**32) % 2**32 ^ z
        return ((z ^ (z >> 14)) % 2**32) / 2**32

def month_of(t):
    import time as _t
    g = _t.gmtime(t)
    return '%04d-%02d' % (g.tm_year, g.tm_mon)

def interp_q(sorted_v, p):
    pos = (len(sorted_v) - 1) * p
    lo = int(math.floor(pos)); hi = int(math.ceil(pos))
    return sorted_v[lo] + (sorted_v[hi] - sorted_v[lo]) * (pos - lo)

def block_boot(groups_a, groups_b=None, draws=10000, seed=20261117):
    keys = sorted(set(groups_a) | set(groups_b or {}))
    A = [groups_a.get(k, (0.0, 0)) for k in keys]
    Bv = [(groups_b or {}).get(k, (0.0, 0)) for k in keys]
    n = len(keys); rng = Mulberry(seed); res = []
    for _ in range(draws):
        sa = sb = 0.0; ca = cb = 0
        for _ in range(n):
            j = int(rng.next() * n)
            sa += A[j][0]; ca += A[j][1]; sb += Bv[j][0]; cb += Bv[j][1]
        if groups_b is None:
            if ca: res.append(sa / ca)
        elif ca and cb:
            res.append(sa / ca - sb / cb)
    res.sort()
    return interp_q(res, 0.025), interp_q(res, 0.975)

def group(trades, key):
    g = {}
    for t in trades:
        m = month_of(t['entry']); s, c = g.get(m, (0.0, 0)); g[m] = (s + t[key], c + 1)
    return g

def main(study):
    man = json.load(open(os.path.join(study, 'raw', 'binance-metrics-manifest.json'), encoding='utf-8'))
    buckets = {}
    for r in man['days']:
        if r['status'] != 200:
            continue
        with zipfile.ZipFile(os.path.join(study, 'raw', 'binance-metrics-zip', 'SOLUSDT-metrics-%s.zip' % r['d'])) as z:
            lines = z.read(z.namelist()[0]).decode('utf-8').splitlines()
        cols = lines[0].split(',')
        it, io_ = cols.index('create_time'), cols.index('sum_open_interest')
        for ln in lines[1:]:
            if not ln:
                continue
            f = ln.split(',')
            s = f[it]
            t = ts(int(s[:4]), int(s[5:7]), int(s[8:10]), int(s[11:13]), int(s[14:16]), int(s[17:19]))
            buckets.setdefault(t // 3600, {})[t] = float(f[io_])
    def OI(h):
        b = buckets.get(h // 3600, {})
        if h in b:
            return b[h]
        prev = buckets.get(h // 3600 - 1, {})
        cand = [t for t in prev if h - 900 <= t < h]
        return prev[max(cand)] if cand else None
    P = {}
    with open(os.path.join(study, '..', 'shared-coinbase-SOL-USD-1h', 'coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv')) as f:
        next(f)
        for ln in f:
            a = ln.split(','); P[int(a[0])] = float(a[1])
    hours = range(ts(2021, 12, 1), W1 + 3600, 3600)
    oi = {h: OI(h) for h in hours}
    r1 = {}; doi = {}
    for h in hours:
        r1[h] = P[h] / P[h - 3600] - 1 if (h in P and h - 3600 in P) else None
        a, b = oi.get(h), oi.get(h - 3600)
        if ZERO_MODE == 'missing':
            ok = a is not None and b is not None and a != 0 and b != 0      # OI = 0 rows are invalid data
        else:
            ok = a is not None and b is not None and b != 0                 # literal: keep zero, only 0/0 or x/0 undefined
        doi[h] = a / b - 1 if ok else None
    def rank(series, h):
        vals = [series[t] for t in range(h - 720 * 3600, h, 3600) if series.get(t) is not None]
        if len(vals) < 600:
            return None
        x = series[h]
        return (sum(1 for v in vals if v < x) + 0.5 * sum(1 for v in vals if v == x)) / len(vals)
    win = [h for h in hours if W0 <= h <= W1]
    cand = [h for h in win if r1[h] is not None and r1[h] <= -0.015]
    rr = {h: rank(r1, h) for h in cand}
    b1_sig = [h for h in cand if rr[h] is not None and rr[h] <= 0.02]
    rule_sig = [h for h in b1_sig if doi[h] is not None and (lambda q: q is not None and q <= 0.02)(rank(doi, h))]
    def select(sig):
        out, busy = [], None
        for h in sig:
            if busy is not None and h < busy:
                continue
            e, x = h + 3600, h + 13 * 3600
            if e not in P or x not in P:
                continue
            g = P[x] / P[e] - 1
            out.append({'h': h, 'entry': e, 'gross': g, 'net': g - 2 * C_BASE, 'stress': g - 2 * C_STRESS})
            busy = x
        return out
    T = select(rule_sig); B1 = select(b1_sig)
    avg = lambda v: sum(v) / len(v)
    net = [t['net'] for t in T]
    lo1, hi1 = block_boot(group(T, 'net'))
    lo2, hi2 = block_boot(group(T, 'net'), group(B1, 'net'))
    half = len(T) // 2
    delay = [P[t['h'] + 14 * 3600] / P[t['h'] + 2 * 3600] - 1 - 2 * C_BASE for t in T if t['h'] + 2 * 3600 in P and t['h'] + 14 * 3600 in P]
    months = {month_of(t['entry']) for t in T}
    r = {
        'window_hours_missing_OI': sum(1 for h in win if oi[h] is None),
        'window_hours_missing_price': sum(1 for h in win if h not in P),
        'signals': len(rule_sig), 'trades': len(T), 'B1_trades': len(B1), 'trade_months': len(months),
        'meanGross_bps': round(avg([t['gross'] for t in T]) * 1e4, 2), 'meanNet_bps': round(avg(net) * 1e4, 2),
        'ci1_bps': [round(lo1 * 1e4, 2), round(hi1 * 1e4, 2)],
        'diffVsB1_bps': round((avg(net) - avg([t['net'] for t in B1])) * 1e4, 2), 'ci2_bps': [round(lo2 * 1e4, 2), round(hi2 * 1e4, 2)],
        'halves_bps': [round(avg(net[:half]) * 1e4, 2), round(avg(net[half:]) * 1e4, 2)],
        'without5best_bps': round(avg(sorted(net)[:-5]) * 1e4, 2), 'meanNetStress_bps': round(avg([t['stress'] for t in T]) * 1e4, 2),
        'delay1h_meanNet_bps': round(avg(delay) * 1e4, 2),
    }
    passes = {'c1': avg(net) > 0 and lo1 > 0, 'c2': avg(net) - avg([t['net'] for t in B1]) > 0 and lo2 > 0,
              'c3': avg(net[:half]) > 0 and avg(net[half:]) > 0, 'c4': avg(sorted(net)[:-5]) > 0 and avg([t['stress'] for t in T]) > 0,
              'c5': avg(delay) > 0, 'c6': len(T) >= 30 and len(months) >= 10}
    win_n = len(win)
    incomplete = r['window_hours_missing_OI'] > 0.02 * win_n or r['window_hours_missing_price'] > 0.01 * win_n or not passes['c6']
    r['pass'] = passes
    r['decision'] = 'INCOMPLETE (not supported)' if incomplete else ('SUPPORTED' if all(passes.values()) else 'NOT SUPPORTED')
    print(json.dumps(r, indent=1))
    prim = os.path.join(study, 'analysis-003-output.json')
    if os.path.exists(prim):
        a = json.load(open(prim)); diffs = 0
        for k in ('window_hours_missing_OI', 'window_hours_missing_price', 'signals', 'trades', 'B1_trades', 'trade_months', 'meanGross_bps', 'meanNet_bps',
                  'ci1_bps', 'diffVsB1_bps', 'ci2_bps', 'halves_bps', 'without5best_bps', 'meanNetStress_bps', 'pass', 'decision'):
            same = a.get(k) == r[k]; diffs += not same
            print(('OK  ' if same else 'DIFF'), k, json.dumps(r[k]), '' if same else 'primary=' + json.dumps(a.get(k)))
        same = a['delay1h']['meanNet_bps'] == r['delay1h_meanNet_bps']; diffs += not same
        print(('OK  ' if same else 'DIFF'), 'delay1h_meanNet_bps', r['delay1h_meanNet_bps'])
        tl = [time_fmt(t['h']) for t in T]
        same = tl == [x[0] for x in a['trade_list']]; diffs += not same
        print(('OK  ' if same else 'DIFF'), 'trade list (%d signal hours)' % len(tl))
        print('MISMATCHES', diffs)

def time_fmt(t):
    import time as _t
    return _t.strftime('%Y-%m-%dT%H:%MZ', _t.gmtime(t))

if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    print('zero-OI handling:', ZERO_MODE)
    main(args[0] if args else os.path.dirname(os.path.abspath(__file__)))

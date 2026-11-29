#!/usr/bin/env python3
"""Protocol 004 — second, independently written implementation (decision replay).
Different code paths from analysis_004.py: plain string parsing, hour-bucket fallback lookup, brute-force
trailing ranks with early exit (evaluated only where a signal is possible), separate bootstrap and cash code.
Standard library only. Usage: python3 replay_004.py [study_dir]"""
import calendar, json, math, os, sys, time, zipfile

def ts(*a): return calendar.timegm(tuple(a) + (0,) * (6 - len(a)) + (0, 0, 0))
W0, W1 = ts(2022, 1, 1), ts(2026, 10, 29)
C0, C1 = 0.0010, 0.0062

class Rng:
    def __init__(self, s): self.s = s % 2**32
    def __call__(self):
        self.s = (self.s + 0x6D2B79F5) % 2**32; z = self.s
        z = ((z ^ (z >> 15)) * (z | 1)) % 2**32
        z = ((z + ((z ^ (z >> 7)) * (z | 61)) % 2**32) % 2**32) ^ z
        return ((z ^ (z >> 14)) % 2**32) / 2**32

def ym(t):
    g = time.gmtime(t); return '%04d-%02d' % (g.tm_year, g.tm_mon)

def q(v, p):
    x = (len(v) - 1) * p; a, b = int(math.floor(x)), int(math.ceil(x)); return v[a] + (v[b] - v[a]) * (x - a)

def boot(ga, gb=None, n_draw=10000, seed=20261118):
    keys = sorted(set(ga) | set(gb or {})); A = [ga.get(k, (0.0, 0)) for k in keys]; B = [(gb or {}).get(k, (0.0, 0)) for k in keys]
    n = len(keys); r = Rng(seed); out = []
    for _ in range(n_draw):
        sa = sb = 0.0; ca = cb = 0
        for _ in range(n):
            j = int(r() * n); sa += A[j][0]; ca += A[j][1]; sb += B[j][0]; cb += B[j][1]
        if gb is None:
            if ca: out.append(sa / ca)
        elif ca and cb: out.append(sa / ca - sb / cb)
    out.sort(); return q(out, 0.025), q(out, 0.975)

def grp(tr):
    g = {}
    for t in tr:
        s, c = g.get(ym(t['e']), (0.0, 0)); g[ym(t['e'])] = (s + t['n'], c + 1)
    return g

def main(study):
    root = os.path.dirname(os.path.abspath(study))
    mdir = os.path.join(root, 'sol-perp-deleveraging-rebound-20261115', 'raw')
    man = json.load(open(os.path.join(mdir, 'binance-metrics-manifest.json'), encoding='utf-8'))
    bucket = {}
    for r in man['days']:
        with zipfile.ZipFile(os.path.join(mdir, 'binance-metrics-zip', 'SOLUSDT-metrics-%s.zip' % r['d'])) as z:
            lines = z.read(z.namelist()[0]).decode('utf-8').splitlines()
        cols = lines[0].split(','); a, b = cols.index('create_time'), cols.index('count_long_short_ratio')
        for ln in lines[1:]:
            f = ln.split(',')
            if len(f) <= b: continue
            s = f[b].strip('"')
            try: v = float(s)
            except ValueError: continue
            if v <= 0: continue
            c = f[a]; t = ts(int(c[:4]), int(c[5:7]), int(c[8:10]), int(c[11:13]), int(c[14:16]), int(c[17:19]))
            bucket.setdefault(t // 3600, {}).setdefault(t, v)
    def L(h):
        bk = bucket.get(h // 3600, {})
        if h in bk: return bk[h]
        pv = bucket.get(h // 3600 - 1, {}); c = [t for t in pv if h - 900 <= t < h]
        return pv[max(c)] if c else None
    P = {}
    with open(os.path.join(root, 'shared-coinbase-SOL-USD-1h', 'coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv')) as f:
        next(f)
        for ln in f:
            x = ln.split(','); P[int(x[0])] = float(x[1])
    hrs = list(range(ts(2021, 12, 1), W1 + 3600, 3600))
    Lv = {h: L(h) for h in hrs}
    r24 = {h: (P[h] / P[h - 86400] - 1) if (h in P and h - 86400 in P) else None for h in hrs}
    def low_rank(series, h, thr):
        x = series.get(h)
        if x is None: return False
        vals = [series[t] for t in range(h - 720 * 3600, h, 3600) if series.get(t) is not None]
        n = len(vals)
        if n < 600: return False
        lim = thr * n; lt = eq = 0
        for v in vals:
            if v < x: lt += 1
            elif v == x: eq += 1
            if lt + 0.5 * eq > lim: return False
        return True
    win = [h for h in hrs if W0 <= h <= W1]
    sig = [h for h in win if low_rank(Lv, h, 0.05)]
    sigB2 = [h for h in win if low_rank(r24, h, 0.05)]
    fr = []
    import glob
    for fn in sorted(glob.glob(os.path.join(root, 'sol-funding-settlement-rebound-20261115', 'raw', 'decoded', 'SOLUSDT-fundingRate-*.csv'))):
        for ln in open(fn).read().splitlines()[1:]:
            ms, iv, rs = ln.split(','); fr.append((int(ms) / 1000.0, float(rs) * 8 / int(iv)))
    fr.sort()
    flow = []
    for k in range(len(fr)):
        if k < 90: flow.append(False); continue
        x = fr[k][1]; prev = [v for _, v in fr[k - 90:k]]
        flow.append((sum(v < x for v in prev) + 0.5 * sum(v == x for v in prev)) / 90 <= 0.05)
    sigB3, k = [], -1
    for h in win:
        while k + 1 < len(fr) and fr[k + 1][0] <= h: k += 1
        if k >= 0 and flow[k]: sigB3.append(h)
    def take(sig, d=1):
        out, busy = [], -1
        for h in sig:
            if h < busy: continue
            e, x = h + d * 3600, h + (d + 48) * 3600
            if e not in P or x not in P: continue
            g = P[x] / P[e] - 1
            out.append({'h': h, 'e': e, 'g': g, 'n': (1 + g) * (1 - C0) / (1 + C0) - 1, 's': (1 + g) * (1 - C1) / (1 + C1) - 1})
            busy = h + 49 * 3600
        return out
    T, B2, B3 = take(sig), take(sigB2), take(sigB3)
    avg = lambda v: sum(v) / len(v)
    nets = [t['n'] for t in T]; half = len(T) // 2
    lo1, hi1 = boot(grp(T)); lo2, hi2 = boot(grp(T), grp(B2))
    D = take([t['h'] for t in T], 2)
    def cash(start, c):
        m = float(start)
        for t in T:
            if m < 10: break
            m = m / (1 + c) * (1 + t['g']) * (1 - c)
        return round(m, 2)
    r = {'window_hours_missing_L': sum(1 for h in win if Lv[h] is None), 'window_hours_missing_price': sum(1 for h in win if h not in P),
         'signals': len(sig), 'trades': len(T), 'trade_months': len({ym(t['e']) for t in T}),
         'meanNet_bps': round(avg(nets) * 1e4, 2), 'ci1_bps': [round(lo1 * 1e4, 2), round(hi1 * 1e4, 2)],
         'diffVsB2_bps': round((avg(nets) - avg([t['n'] for t in B2])) * 1e4, 2), 'ci2_bps': [round(lo2 * 1e4, 2), round(hi2 * 1e4, 2)],
         'diffVsB3_bps': round((avg(nets) - avg([t['n'] for t in B3])) * 1e4, 2),
         'halves_bps': [round(avg(nets[:half]) * 1e4, 2), round(avg(nets[half:]) * 1e4, 2)], 'without5best_bps': round(avg(sorted(nets)[:-5]) * 1e4, 2),
         'meanNetStress_bps': round(avg([t['s'] for t in T]) * 1e4, 2), 'delay1h_meanNet_bps': round(avg([t['n'] for t in D]) * 1e4, 2),
         'cash_final': [cash(1000, C0), cash(10000, C0), cash(1000, C1)]}
    ps = {'c1': avg(nets) > 0 and lo1 > 0, 'c2': avg(nets) - avg([t['n'] for t in B2]) >= 0.0025 and lo2 > 0, 'c3': avg(nets) > avg([t['n'] for t in B3]),
          'c4': avg(nets[:half]) > 0 and avg(nets[half:]) > 0, 'c5': avg(sorted(nets)[:-5]) > 0 and avg([t['s'] for t in T]) > 0,
          'c6': avg([t['n'] for t in D]) > 0, 'c7': r['cash_final'][0] > 1000 and r['cash_final'][1] > 10000, 'c8': len(T) >= 30 and r['trade_months'] >= 10}
    inc = r['window_hours_missing_L'] > 0.05 * len(win) or r['window_hours_missing_price'] > 0.01 * len(win) or not ps['c8']
    r['pass'] = ps; r['decision'] = 'INCOMPLETE (not supported)' if inc else ('SUPPORTED' if all(ps.values()) else 'NOT SUPPORTED')
    print(json.dumps(r, indent=1))
    pf = os.path.join(study, 'analysis-004-output.json')
    if os.path.exists(pf):
        a = json.load(open(pf)); bad = 0
        pairs = [(k, a.get(k), r[k]) for k in ('window_hours_missing_L', 'window_hours_missing_price', 'signals', 'trades', 'trade_months', 'meanNet_bps', 'ci1_bps',
                                               'diffVsB2_bps', 'ci2_bps', 'diffVsB3_bps', 'halves_bps', 'without5best_bps', 'meanNetStress_bps', 'pass', 'decision')]
        pairs += [('delay1h', a['delay1h']['meanNet_bps'], r['delay1h_meanNet_bps']), ('cash_final', [x['final_cash'] for x in a['cash_accounts']], r['cash_final']),
                  ('trade list', [x[0] for x in a['trade_list']], [time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime(t['h'])) for t in T])]
        for k, x, y in pairs:
            ok = x == y; bad += not ok
            print(('OK  ' if ok else 'DIFF'), k, '' if ok else ('primary=%s replay=%s' % (json.dumps(x)[:120], json.dumps(y)[:120])))
        print('MISMATCHES', bad)

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__)))

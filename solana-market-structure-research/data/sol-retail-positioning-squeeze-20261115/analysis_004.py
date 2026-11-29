#!/usr/bin/env python3
"""Protocol 004 (SOL retail-positioning squeeze): primary implementation. Rules exactly as frozen in
protocol-004.md (sha256 f7fb0658...). Local files only, standard library only.
Usage: python3 analysis_004.py [study_dir] [--json out.json]"""
import bisect, calendar, csv, glob, io, json, math, os, sys, time, zipfile

H = 3600
WIN0 = calendar.timegm((2022, 1, 1, 0, 0, 0)); WIN1 = calendar.timegm((2026, 10, 29, 0, 0, 0))
BASE, STRESS = 0.0010, 0.0062
HOLD = 48

def mulberry32(seed):
    a = seed & 0xFFFFFFFF
    def rnd():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return rnd

def mon(t): return time.strftime('%Y-%m', time.gmtime(t))
def mean(v): return sum(v) / len(v) if v else None
def bps(x): return None if x is None else round(x * 1e4, 2)
def quant(v, p):
    h = (len(v) - 1) * p; lo, hi = math.floor(h), math.ceil(h)
    return v[lo] + (v[hi] - v[lo]) * (h - lo)

def mboot(tr, key, B=10000, seed=20261118):
    g = {}
    for t in tr:
        a = g.setdefault(mon(t['entry']), [0.0, 0]); a[0] += t[key]; a[1] += 1
    arr = [g[k] for k in sorted(g)]; n = len(arr); rnd = mulberry32(seed); m = []
    for _ in range(B):
        s = 0.0; c = 0
        for _ in range(n):
            x = arr[math.floor(rnd() * n)]; s += x[0]; c += x[1]
        if c: m.append(s / c)
    m.sort(); return quant(m, 0.025), quant(m, 0.975)

def mboot_diff(A, Bt, key, B=10000, seed=20261118):
    g = {}
    for t in A:
        a = g.setdefault(mon(t['entry']), [0.0, 0, 0.0, 0]); a[0] += t[key]; a[1] += 1
    for t in Bt:
        a = g.setdefault(mon(t['entry']), [0.0, 0, 0.0, 0]); a[2] += t[key]; a[3] += 1
    arr = [g[k] for k in sorted(g)]; n = len(arr); rnd = mulberry32(seed); m = []
    for _ in range(B):
        sa = sb = 0.0; ca = cb = 0
        for _ in range(n):
            x = arr[math.floor(rnd() * n)]; sa += x[0]; ca += x[1]; sb += x[2]; cb += x[3]
        if ca and cb: m.append(sa / ca - sb / cb)
    m.sort(); return quant(m, 0.025), quant(m, 0.975)

def parse_ct(s):
    return calendar.timegm((int(s[0:4]), int(s[5:7]), int(s[8:10]), int(s[11:13]), int(s[14:16]), int(s[17:19])))

def load_ratio(root):
    mdir = os.path.join(root, 'sol-perp-deleveraging-rebound-20261115', 'raw')
    man = json.load(open(os.path.join(mdir, 'binance-metrics-manifest.json'), encoding='utf-8'))
    L, rows, invalid = {}, 0, 0
    for r in man['days']:
        with zipfile.ZipFile(os.path.join(mdir, 'binance-metrics-zip', f"SOLUSDT-metrics-{r['d']}.zip")) as z:
            text = z.read(z.namelist()[0]).decode('utf-8')
        rd = csv.reader(io.StringIO(text)); hdr = next(rd)
        it, il = hdr.index('create_time'), hdr.index('count_long_short_ratio')
        for row in rd:
            if not row: continue
            rows += 1
            try:
                v = float(row[il])
            except (ValueError, IndexError):
                invalid += 1; continue
            if not v > 0:
                invalid += 1; continue
            L.setdefault(parse_ct(row[it]), v)
    return L, rows, invalid

def load_prices(root):
    P = {}
    with open(os.path.join(root, 'shared-coinbase-SOL-USD-1h', 'coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv')) as f:
        rd = csv.reader(f); next(rd)
        for row in rd: P[int(row[0])] = float(row[1])
    return P

def load_funding(root):
    recs = []
    for fn in sorted(glob.glob(os.path.join(root, 'sol-funding-settlement-rebound-20261115', 'raw', 'decoded', 'SOLUSDT-fundingRate-*.csv'))):
        with open(fn) as f:
            rd = csv.reader(f); next(rd)
            for ms, iv, rs in rd: recs.append((int(ms) / 1000.0, float(rs) * 8 / int(iv)))
    recs.sort()
    ranks = []
    for k, (t, f) in enumerate(recs):
        if k < 90: ranks.append(None); continue
        prev = [x[1] for x in recs[k - 90:k]]
        ranks.append((sum(1 for v in prev if v < f) + 0.5 * sum(1 for v in prev if v == f)) / 90)
    return recs, ranks

def trailing_ranks(hours, x):
    win, out = [], {}
    for idx, h in enumerate(hours):
        if idx > 0:
            prev = hours[idx - 1]
            if x.get(prev) is not None: bisect.insort(win, x[prev])
            old = h - 721 * H
            if x.get(old) is not None: del win[bisect.bisect_left(win, x[old])]
        v = x.get(h)
        if v is None or len(win) < 600: out[h] = None; continue
        lt = bisect.bisect_left(win, v); eq = bisect.bisect_right(win, v) - lt
        out[h] = (lt + 0.5 * eq) / len(win)
    return out

def net_of(g, c): return (1 + g) * (1 - c) / (1 + c) - 1

def select(signals, P, delay=1, hold=HOLD):
    tr, last_exit = [], -1
    for h in signals:
        if h < last_exit: continue
        e, x = h + delay * H, h + (delay + hold) * H
        if P.get(e) is None or P.get(x) is None: continue
        g = P[x] / P[e] - 1
        tr.append({'h': h, 'entry': e, 'exit': x, 'gross': g, 'net': net_of(g, BASE), 'net_stress': net_of(g, STRESS)})
        last_exit = h + (1 + hold) * H
    return tr

def cash_account(tr, start, c):
    cash, peak, dd = float(start), float(start), 0.0; n = 0
    for t in tr:
        if cash < 10: break
        notional = cash / (1 + c)
        cash = notional * (1 + t['gross']) * (1 - c); n += 1
        peak = max(peak, cash); dd = min(dd, cash / peak - 1)
    years = (WIN1 + (1 + HOLD) * H - WIN0) / (365.25 * 86400)
    return {'start': start, 'cost_per_side': c, 'entries': n, 'final_cash': round(cash, 2), 'return_pct': round((cash / start - 1) * 100, 2),
            'annualized_pct': round(((cash / start) ** (1 / years) - 1) * 100, 2), 'max_drawdown_pct': round(dd * 100, 2)}

def run(root):
    L, rows, invalid = load_ratio(root); P = load_prices(root); recs, frk = load_funding(root)
    times = sorted(L)
    def Lh(h):
        if h in L: return L[h]
        k = bisect.bisect_left(times, h) - 1
        return L[times[k]] if (k >= 0 and times[k] >= h - 900) else None
    start = calendar.timegm((2021, 12, 1, 0, 0, 0))
    hours = list(range(start, WIN1 + H, H))
    Lx = {h: Lh(h) for h in hours}
    r24 = {h: (P[h] / P[h - 24 * H] - 1) if (h in P and (h - 24 * H) in P) else None for h in hours}
    rkL = trailing_ranks(hours, Lx); rk24 = trailing_ranks(hours, r24)
    win = [h for h in hours if WIN0 <= h <= WIN1]
    out = {'window_hours': len(win), 'ratio_rows': rows, 'ratio_invalid_rows': invalid,
           'window_hours_missing_L': sum(1 for h in win if Lx[h] is None), 'window_hours_missing_price': sum(1 for h in win if h not in P)}
    incomplete = out['window_hours_missing_L'] > 0.05 * len(win) or out['window_hours_missing_price'] > 0.01 * len(win)
    sig = [h for h in win if rkL[h] is not None and rkL[h] <= 0.05]
    tr = select(sig, P)
    b2 = select([h for h in win if rk24[h] is not None and rk24[h] <= 0.05], P)
    fts = [x[0] for x in recs]
    def frank(h):
        k = bisect.bisect_right(fts, h) - 1
        return frk[k] if k >= 0 else None
    b3 = select([h for h in win if (lambda q: q is not None and q <= 0.05)(frank(h))], P)
    clock = [net_of(P[h + 49 * H] / P[h + H] - 1, BASE) for h in win if (h + H) in P and (h + 49 * H) in P]
    out.update({'signals': len(sig), 'trades': len(tr), 'trade_months': len({mon(t['entry']) for t in tr}),
                'B1_clock': {'n': len(clock), 'meanNet_bps': bps(mean(clock))},
                'B2_recent_drop': {'n': len(b2), 'meanNet_bps': bps(mean([t['net'] for t in b2]))},
                'B3_low_funding': {'n': len(b3), 'meanNet_bps': bps(mean([t['net'] for t in b3]))}})
    if not tr:
        out['decision'] = 'INCOMPLETE'; return out, tr
    net = [t['net'] for t in tr]
    lo1, hi1 = mboot(tr, 'net'); lo2, hi2 = mboot_diff(tr, b2, 'net')
    d2 = mean(net) - mean([t['net'] for t in b2]); d3 = mean(net) - mean([t['net'] for t in b3])
    half = len(tr) // 2
    w5 = mean(sorted(net)[:-5]); st = mean([t['net_stress'] for t in tr])
    dl = select([t['h'] for t in tr], P, delay=2)
    dl_mean = mean([t['net'] for t in dl])
    accts = [cash_account(tr, 1000, BASE), cash_account(tr, 10000, BASE), cash_account(tr, 1000, STRESS)]
    out.update({'meanGross_bps': bps(mean([t['gross'] for t in tr])), 'meanNet_bps': bps(mean(net)), 'ci1_bps': [bps(lo1), bps(hi1)],
                'diffVsB2_bps': bps(d2), 'ci2_bps': [bps(lo2), bps(hi2)], 'diffVsB3_bps': bps(d3),
                'halves_bps': [bps(mean(net[:half])), bps(mean(net[half:]))], 'without5best_bps': bps(w5), 'meanNetStress_bps': bps(st),
                'delay1h': {'n': len(dl), 'meanNet_bps': bps(dl_mean)}, 'cash_accounts': accts})
    passes = {'c1': mean(net) > 0 and lo1 > 0, 'c2': d2 >= 0.0025 and lo2 > 0, 'c3': d3 > 0,
              'c4': mean(net[:half]) > 0 and mean(net[half:]) > 0, 'c5': w5 > 0 and st > 0, 'c6': dl_mean is not None and dl_mean > 0,
              'c7': accts[0]['final_cash'] > 1000 and accts[1]['final_cash'] > 10000,
              'c8': len(tr) >= 30 and out['trade_months'] >= 10}
    out['pass'] = passes
    out['decision'] = 'INCOMPLETE (not supported)' if (incomplete or not passes['c8']) else ('SUPPORTED' if all(passes.values()) else 'NOT SUPPORTED')
    d = {}
    for hold in (24, 72):
        v = [net_of(P[t['h'] + (1 + hold) * H] / P[t['h'] + H] - 1, BASE) for t in tr if (t['h'] + (1 + hold) * H) in P]
        d[f'hold{hold}h_meanNet_bps'] = bps(mean(v))
    mirror = select([h for h in win if rkL[h] is not None and rkL[h] >= 0.95], P)
    d['crowded_long_mirror'] = {'n': len(mirror), 'meanNet_bps': bps(mean([t['net'] for t in mirror]))}
    by = {}
    for t in tr: by.setdefault(time.gmtime(t['entry']).tm_year, []).append(t['net'])
    d['by_year'] = {str(y): [len(v), bps(mean(v))] for y, v in sorted(by.items())}
    gs = sorted(t['gross'] for t in tr)
    d['gross'] = {'median_bps': bps(quant(gs, 0.5)), 'q25_bps': bps(quant(gs, 0.25)), 'q75_bps': bps(quant(gs, 0.75)), 'share_positive': round(sum(1 for g in gs if g > 0) / len(gs), 3)}
    mpath = os.path.join(root, 'sol-retail-positioning-squeeze-20261115', 'raw', 'coinbase-SOL-USD-1m-candles-traded.csv')
    if os.path.exists(mpath):
        m1 = {}
        with open(mpath) as f:
            for r in csv.DictReader(f): m1[(int(r['signal_hour']), r['role'])] = (int(r['minute_start_unix']), float(r['open']))
        v = [net_of(m1[(t['h'], 'exit')][1] / m1[(t['h'], 'entry')][1] - 1, BASE) for t in tr
             if (t['h'], 'entry') in m1 and (t['h'], 'exit') in m1 and m1[(t['h'], 'entry')][0] == t['h'] + 900 and m1[(t['h'], 'exit')][0] == t['h'] + 900 + HOLD * H]
        d['minute_entry_h+15m'] = {'n': len(v), 'missing': len(tr) - len(v), 'meanNet_bps': bps(mean(v))}
    out['descriptive'] = d
    out['trade_list'] = [[time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime(t['h'])), round(t['gross'] * 1e4, 2)] for t in tr]
    return out, tr

if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    study = os.path.abspath(args[0] if args else os.path.dirname(os.path.abspath(__file__)))
    out, tr = run(os.path.dirname(study))
    print(json.dumps({k: v for k, v in out.items() if k != 'trade_list'}, indent=1))
    if '--json' in sys.argv:
        json.dump(out, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)

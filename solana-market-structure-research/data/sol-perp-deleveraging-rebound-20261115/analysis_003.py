#!/usr/bin/env python3
"""Protocol 003 (SOL perp deleveraging rebound): primary implementation.

Inputs (local files only):
  raw/binance-metrics-zip/SOLUSDT-metrics-YYYY-MM-DD.zip  (Binance public archive, verified against .CHECKSUM)
  raw/binance-metrics-manifest.json                        (per-file sha256, CHECKSUM text, Last-Modified, fetch time)
  ../shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv
  raw/coinbase-SOL-USD-1m-candles-traded.csv              (optional; minute descriptive only)
Rules are exactly those frozen in protocol-003.md (sha256 1e65d320...). Standard library only.
Usage: python3 analysis_003.py [study_dir] [--json out.json]
"""
import bisect, calendar, csv, glob, io, json, math, os, sys, time, zipfile

H = 3600
WIN0 = calendar.timegm((2022, 1, 1, 0, 0, 0))
WIN1 = calendar.timegm((2026, 10, 31, 0, 0, 0))
BASE, STRESS = 0.0040, 0.0090
RANK_N, RANK_MIN = 720, 600

def mulberry32(seed):
    a = seed & 0xFFFFFFFF
    def rnd():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return rnd

def mon(t):
    return time.strftime('%Y-%m', time.gmtime(t))

def quant(v, p):
    h = (len(v) - 1) * p; lo, hi = math.floor(h), math.ceil(h)
    return v[lo] + (v[hi] - v[lo]) * (h - lo)

def mboot(trades, key, B=10000, seed=20261117):
    g = {}
    for tr in trades:
        a = g.setdefault(mon(tr['entry']), [0.0, 0]); a[0] += tr[key]; a[1] += 1
    arr = [g[k] for k in sorted(g)]; n = len(arr); rnd = mulberry32(seed); m = []
    for _ in range(B):
        s = 0.0; c = 0
        for _ in range(n):
            x = arr[math.floor(rnd() * n)]; s += x[0]; c += x[1]
        if c: m.append(s / c)
    m.sort()
    return {'months': n, 'lo': quant(m, 0.025), 'hi': quant(m, 0.975)}

def mboot_diff(A, Bt, key, B=10000, seed=20261117):
    g = {}
    for tr in A:
        a = g.setdefault(mon(tr['entry']), [0.0, 0, 0.0, 0]); a[0] += tr[key]; a[1] += 1
    for tr in Bt:
        a = g.setdefault(mon(tr['entry']), [0.0, 0, 0.0, 0]); a[2] += tr[key]; a[3] += 1
    arr = [g[k] for k in sorted(g)]; n = len(arr); rnd = mulberry32(seed); m = []
    for _ in range(B):
        sa = sb = 0.0; ca = cb = 0
        for _ in range(n):
            x = arr[math.floor(rnd() * n)]; sa += x[0]; ca += x[1]; sb += x[2]; cb += x[3]
        if ca and cb: m.append(sa / ca - sb / cb)
    m.sort()
    return {'months': n, 'draws': len(m), 'lo': quant(m, 0.025), 'hi': quant(m, 0.975)}

def mean(v):
    return sum(v) / len(v) if v else None

def bps(x):
    return None if x is None else round(x * 1e4, 2)

def parse_ct(s):
    return calendar.timegm((int(s[0:4]), int(s[5:7]), int(s[8:10]), int(s[11:13]), int(s[14:16]), int(s[17:19])))

def load_oi(study):
    man = json.load(open(os.path.join(study, 'raw', 'binance-metrics-manifest.json'), encoding='utf-8'))
    oi, dup_conflicts, rows = {}, 0, 0
    for r in man['days']:
        if r.get('status') != 200:
            continue
        with zipfile.ZipFile(os.path.join(study, 'raw', 'binance-metrics-zip', f"SOLUSDT-metrics-{r['d']}.zip")) as z:
            text = z.read(z.namelist()[0]).decode('utf-8')
        rd = csv.reader(io.StringIO(text)); hdr = next(rd)
        i_t, i_oi = hdr.index('create_time'), hdr.index('sum_open_interest')
        for row in rd:
            if not row:
                continue
            t = parse_ct(row[i_t]); v = float(row[i_oi]); rows += 1
            if t in oi and oi[t] != v:
                dup_conflicts += 1
                continue
            oi.setdefault(t, v)
    return man, oi, rows, dup_conflicts

def load_prices(study):
    P = {}
    with open(os.path.join(study, '..', 'shared-coinbase-SOL-USD-1h', 'coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv')) as f:
        rd = csv.reader(f); next(rd)
        for row in rd:
            P[int(row[0])] = float(row[1])
    return P

def trailing_ranks(hours, x):
    """rank at h over the previous RANK_N clock hours with non-missing x (sliding sorted window)."""
    win, out = [], {}
    for idx, h in enumerate(hours):
        if idx > 0:
            prev = hours[idx - 1]
            if x.get(prev) is not None:
                bisect.insort(win, x[prev])
            old = h - (RANK_N + 1) * H
            if x.get(old) is not None:
                del win[bisect.bisect_left(win, x[old])]
        v = x.get(h)
        if v is None or len(win) < RANK_MIN:
            out[h] = None; continue
        lt = bisect.bisect_left(win, v); eq = bisect.bisect_right(win, v) - lt
        out[h] = (lt + 0.5 * eq) / len(win)
    return out

def take_nonoverlap(signal_hours, P, hold=12, delay=1):
    trades, last_exit, unvaluable = [], -1, 0
    for h in signal_hours:
        if h < last_exit:
            continue
        e, x = h + delay * H, h + (delay + hold) * H
        if P.get(e) is None or P.get(x) is None:
            unvaluable += 1; continue
        g = P[x] / P[e] - 1
        trades.append({'h': h, 'entry': e, 'exit': x, 'gross': g, 'net': g - 2 * BASE, 'net_stress': g - 2 * STRESS})
        last_exit = h + (1 + hold) * H
    return trades, unvaluable

def run(study):
    man, oi, nrows, conflicts = load_oi(study)
    P = load_prices(study)
    times = sorted(oi)
    def OI(h):
        if h in oi:
            return oi[h]
        k = bisect.bisect_left(times, h) - 1
        if k >= 0 and times[k] >= h - 900:
            return oi[times[k]]
        return None
    start = calendar.timegm((2021, 12, 1, 0, 0, 0))
    hours = list(range(start, WIN1 + 30 * H, H))
    oih = {h: OI(h) for h in hours}
    # OI = 0 rows (201 rows on 23 days in the archive) are invalid data and are treated as missing
    d_oi = {h: (oih[h] / oih[h - H] - 1) if (oih.get(h) not in (None, 0.0) and oih.get(h - H) not in (None, 0.0)) else None for h in hours}
    r1 = {h: (P[h] / P[h - H] - 1) if (P.get(h) and P.get(h - H)) else None for h in hours}
    rk_d = trailing_ranks(hours, d_oi); rk_r = trailing_ranks(hours, r1)
    win = [h for h in hours if WIN0 <= h <= WIN1]
    out = {'window_hours': len(win), 'metrics_rows': nrows, 'duplicate_timestamp_conflicts': conflicts,
           'days_in_manifest': len(man['days']), 'days_ok': sum(1 for r in man['days'] if r.get('status') == 200),
           'days_checksum_ok': sum(1 for r in man['days'] if r.get('ckOk'))}
    out['window_hours_missing_OI'] = sum(1 for h in win if oih.get(h) is None)
    out['window_hours_missing_price'] = sum(1 for h in win if P.get(h) is None)
    out['window_hours_OI_exact_on_hour'] = sum(1 for h in win if h in oi)
    incomplete = out['window_hours_missing_OI'] > 0.02 * len(win) or out['window_hours_missing_price'] > 0.01 * len(win)
    sig = [h for h in win if rk_d[h] is not None and rk_r[h] is not None and rk_d[h] <= 0.02 and rk_r[h] <= 0.02 and r1[h] <= -0.015]
    sigB1 = [h for h in win if rk_r[h] is not None and rk_r[h] <= 0.02 and r1[h] <= -0.015]
    sigB3 = [h for h in win if rk_d[h] is not None and rk_d[h] <= 0.02]
    tr, unv = take_nonoverlap(sig, P); b1, unv1 = take_nonoverlap(sigB1, P); b3, _ = take_nonoverlap(sigB3, P)
    out['signals'] = len(sig); out['trades'] = len(tr); out['unvaluable_signals'] = unv
    out['B1_signals'] = len(sigB1); out['B1_trades'] = len(b1); out['B3_trades'] = len(b3)
    months = sorted({mon(t['entry']) for t in tr}); out['trade_months'] = len(months)
    out['trades_by_year'] = {}
    for t in tr:
        y = str(time.gmtime(t['entry']).tm_year); out['trades_by_year'][y] = out['trades_by_year'].get(y, 0) + 1
    clock = [P[h + 13 * H] / P[h + H] - 1 for h in win if P.get(h + H) and P.get(h + 13 * H)]
    out['B2_clock'] = {'n': len(clock), 'meanGross_bps': bps(mean(clock)), 'meanNet_bps': bps(mean(clock) - 2 * BASE)}
    if not tr:
        out['decision'] = 'INCOMPLETE (no trades)'; return out, tr, b1
    net = [t['net'] for t in tr]; gross = [t['gross'] for t in tr]
    out['meanGross_bps'] = bps(mean(gross)); out['meanNet_bps'] = bps(mean(net)); out['meanNetStress_bps'] = bps(mean([t['net_stress'] for t in tr]))
    c1 = mboot(tr, 'net'); out['ci1_bps'] = [bps(c1['lo']), bps(c1['hi'])]
    out['B1'] = {'n': len(b1), 'meanGross_bps': bps(mean([t['gross'] for t in b1])), 'meanNet_bps': bps(mean([t['net'] for t in b1]))}
    out['B3'] = {'n': len(b3), 'meanGross_bps': bps(mean([t['gross'] for t in b3])), 'meanNet_bps': bps(mean([t['net'] for t in b3]))}
    diff = mean(net) - mean([t['net'] for t in b1]); c2 = mboot_diff(tr, b1, 'net')
    out['diffVsB1_bps'] = bps(diff); out['ci2_bps'] = [bps(c2['lo']), bps(c2['hi'])]
    half = len(tr) // 2
    h1, h2 = mean(net[:half]) if half else None, mean(net[half:])
    out['halves_bps'] = [bps(h1), bps(h2)]
    w5 = mean(sorted(net)[:-5]) if len(net) > 5 else None
    out['without5best_bps'] = bps(w5)
    dl = [P[t['h'] + 14 * H] / P[t['h'] + 2 * H] - 1 - 2 * BASE for t in tr if P.get(t['h'] + 2 * H) and P.get(t['h'] + 14 * H)]
    out['delay1h'] = {'n': len(dl), 'meanNet_bps': bps(mean(dl))}
    passes = {
        'c1': mean(net) > 0 and c1['lo'] > 0,
        'c2': diff > 0 and c2['lo'] > 0,
        'c3': h1 is not None and h1 > 0 and h2 > 0,
        'c4': w5 is not None and w5 > 0 and mean([t['net_stress'] for t in tr]) > 0,
        'c5': bool(dl) and mean(dl) > 0,
        'c6': len(tr) >= 30 and len(months) >= 10,
    }
    out['pass'] = passes
    if incomplete or not passes['c6']:
        out['decision'] = 'INCOMPLETE (not supported)'
    else:
        out['decision'] = 'SUPPORTED' if all(passes.values()) else 'NOT SUPPORTED'
    # descriptive only
    d = {}
    for hold in (4, 24):
        v = [P[t['h'] + (1 + hold) * H] / P[t['h'] + H] - 1 - 2 * BASE for t in tr if P.get(t['h'] + (1 + hold) * H)]
        d[f'hold{hold}h_meanNet_bps'] = bps(mean(v)); d[f'hold{hold}h_n'] = len(v)
    gs = sorted(gross)
    d['gross_distribution_bps'] = {'min': bps(gs[0]), 'q25': bps(quant(gs, 0.25)), 'median': bps(quant(gs, 0.5)), 'q75': bps(quant(gs, 0.75)), 'max': bps(gs[-1]),
                                   'share_positive': round(sum(1 for g in gs if g > 0) / len(gs), 3)}
    d['breakEvenCostPerSide_bps'] = round(mean(gross) * 1e4 / 2, 2)
    span = (tr[-1]['entry'] - tr[0]['entry']) / (365.25 * 86400) if len(tr) > 1 else None
    tpy = len(tr) / span if span else None
    acct = {}
    for notional in (1000, 10000):
        for label, key in (('base', 'net'), ('stress', 'net_stress')):
            pnl = [notional * t[key] for t in tr]; cum = peak = dd = 0.0
            for x in pnl:
                cum += x; peak = max(peak, cum); dd = min(dd, cum - peak)
            acct[f'usd{notional}_{label}'] = {'perTrade': round(mean(pnl), 2), 'perYear': round(mean(pnl) * tpy) if tpy else None,
                                              'total': round(sum(pnl)), 'maxDD': round(dd)}
    d['account'] = acct; d['tradesPerYear'] = round(tpy, 1) if tpy else None; d['activeSpanYears'] = round(span, 2) if span else None
    d['first_trade_entry'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(tr[0]['entry']))
    d['last_trade_entry'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(tr[-1]['entry']))
    mpath = os.path.join(study, 'raw', 'coinbase-SOL-USD-1m-candles-traded.csv')
    if os.path.exists(mpath):
        m1 = {}
        with open(mpath) as f:
            for r in csv.DictReader(f):
                m1[(int(r['signal_hour']), r['role'])] = (int(r['minute_start_unix']), float(r['open']))
        v = []
        for t in tr:
            a, b = m1.get((t['h'], 'entry')), m1.get((t['h'], 'exit'))
            if a and b and a[0] == t['h'] + 900 and b[0] == t['h'] + 900 + 12 * H:
                v.append(b[1] / a[1] - 1 - 2 * BASE)
        d['minute_entry_h+15m'] = {'n': len(v), 'missing': len(tr) - len(v), 'meanNet_bps': bps(mean(v))}
    out['descriptive'] = d
    lm_late = 0
    for r in man['days']:
        if r.get('status') == 200 and r.get('lastModified'):
            lm = calendar.timegm(time.strptime(r['lastModified'], '%a, %d %b %Y %H:%M:%S GMT'))
            if lm - calendar.timegm(time.strptime(r['d'], '%Y-%m-%d')) > 7 * 86400:
                lm_late += 1
    out['files_last_modified_more_than_7_days_after_their_date'] = lm_late
    return out, tr, b1

if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    study = args[0] if args else os.path.dirname(os.path.abspath(__file__))
    out, tr, b1 = run(study)
    out['trade_list'] = [[time.strftime('%Y-%m-%dT%H:%MZ', time.gmtime(t['h'])), round(t['gross'] * 1e4, 2)] for t in tr]
    print(json.dumps({k: v for k, v in out.items() if k != 'trade_list'}, indent=1))
    if '--json' in sys.argv:
        json.dump(out, open(sys.argv[sys.argv.index('--json') + 1], 'w'), indent=1)

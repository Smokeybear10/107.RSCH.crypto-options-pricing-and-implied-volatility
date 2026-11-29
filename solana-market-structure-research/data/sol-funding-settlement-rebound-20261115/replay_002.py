#!/usr/bin/env python3
"""Independent replay of protocol 002 (SOL funding-settlement rebound) from local files only.

Reads raw/decoded/ (run decode_inputs_002.py first) and raw/coinbase-SOL-USD-1m-candles-traded.csv.
Re-implements events, trailing ranks, the trade rule, baselines, all six decision criteria,
descriptive checks and the $1k/$10k account arithmetic. The month-block bootstrap uses a
bit-exact port of the mulberry32 generator (seed 20261116, B = 10,000) used in the browser run.
If browser-state/browser-state-snapF-*.json.gz is present, prints a side-by-side comparison
with the browser results (comparison only; nothing is read from it for the computations).
Standard library only. Usage: python3 replay_002.py [study_dir] [--json out.json]
"""
import calendar, csv, glob, gzip, json, math, os, sys, time

C_SIDE = 0.0005          # 5 bps per side
FIXED = 0.02             # $ per side
WIN_START = calendar.timegm((2022, 1, 1, 0, 0, 0))
WIN_END = calendar.timegm((2026, 10, 31, 16, 0, 0))
H = 3600

def mulberry32(seed):
    a = seed & 0xFFFFFFFF
    def rnd():
        nonlocal a
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return rnd

def mon(T):
    return time.strftime('%Y-%m', time.gmtime(T))

def quant(sorted_vals, p):
    h = (len(sorted_vals) - 1) * p
    lo, hi = math.floor(h), math.ceil(h)
    return sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (h - lo)

def mboot(items, val, B=10000, seed=20261116):
    g = {}
    for it in items:
        v = val(it)
        if v is None:
            continue
        a = g.setdefault(mon(it['T']), [0.0, 0])
        a[0] += v; a[1] += 1
    arr = [g[k] for k in sorted(g)]
    n = len(arr); rnd = mulberry32(seed); m = []
    for _ in range(B):
        s = 0.0; c = 0
        for _ in range(n):
            x = arr[math.floor(rnd() * n)]
            s += x[0]; c += x[1]
        if c:
            m.append(s / c)
    m.sort()
    return {'months': n, 'lo': quant(m, 0.025), 'hi': quant(m, 0.975)}

def mboot_diff(A, valA, Bs, valB, B=10000, seed=20261116):
    g = {}
    def add(it, v, slot):
        if v is None:
            return
        a = g.setdefault(mon(it['T']), [0.0, 0, 0.0, 0])
        a[slot] += v; a[slot + 1] += 1
    for it in A: add(it, valA(it), 0)
    for it in Bs: add(it, valB(it), 2)
    arr = [g[k] for k in sorted(g)]
    n = len(arr); rnd = mulberry32(seed); m = []
    for _ in range(B):
        sa = ca = sb = cb = 0
        sa = sb = 0.0
        for _ in range(n):
            x = arr[math.floor(rnd() * n)]
            sa += x[0]; ca += x[1]; sb += x[2]; cb += x[3]
        if ca and cb:
            m.append(sa / ca - sb / cb)
    m.sort()
    return {'months': n, 'draws': len(m), 'lo': quant(m, 0.025), 'hi': quant(m, 0.975)}

def bps(x):
    return None if x is None else round(x * 1e4, 2)

def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None

def load(study):
    dec = os.path.join(study, 'raw', 'decoded')
    recs = []
    for fn in sorted(glob.glob(os.path.join(dec, 'SOLUSDT-fundingRate-*.csv'))):
        with open(fn, encoding='utf-8', newline='') as f:
            rows = list(csv.reader(f))
        assert rows[0] == ['calc_time', 'funding_interval_hours', 'last_funding_rate'], rows[0]
        for ms, iv, rs in rows[1:]:
            ms = int(ms)
            recs.append({'ms': ms, 'iv': int(iv), 'rs': rs, 'r': float(rs), 'T': math.floor(ms / 3.6e6 + 0.5) * H})
    opens = {}
    with open(os.path.join(dec, 'coinbase-SOL-USD-1h-opens-used.csv'), encoding='utf-8') as f:
        rd = csv.reader(f); next(rd)
        for h, o in rd:
            opens[int(h)] = float(o)
    m1 = {}
    with open(os.path.join(study, 'raw', 'coinbase-SOL-USD-1m-candles-traded.csv'), encoding='utf-8') as f:
        rd = csv.DictReader(f)
        for r in rd:
            m1[(int(r['settlement_T']), r['role'])] = (int(r['minute_start_unix']), float(r['open']))
    return recs, opens, m1

def replay(study):
    recs, opens, m1 = load(study)
    op = lambda h: opens.get(h)
    def rr(a, b):
        x, y = op(a), op(b)
        return y / x - 1 if (x and y) else None
    ev = []
    for i in range(1, len(recs)):
        p = recs[i - 1]
        ev.append({'i': i, 'T': recs[i]['T'], 'ivT': recs[i]['iv'], 'fprev': p['r'] * 8 / p['iv'], 'fprevRaw': p['rs'],
                   'prevT': p['T'], 'prevIv': p['iv'], 'prevMs': p['ms']})
    for k, e in enumerate(ev):
        if k < 90:
            e['rank'] = None; continue
        lt = sum(1 for j in range(k - 90, k) if ev[j]['fprev'] < e['fprev'])
        eq = sum(1 for j in range(k - 90, k) if ev[j]['fprev'] == e['fprev'])
        e['rank'] = (lt + 0.5 * eq) / 90
    for e in ev:
        T = e['T']
        e['rPost'] = rr(T, T + H); e['rPre'] = rr(T - H, T); e['q'] = rr(T - 8 * H, T - H); e['rLate'] = rr(T + H, T + 2 * H)
    for k, e in enumerate(ev):
        if e['q'] is None:
            e['qRank'] = None; continue
        prev = []
        j = k - 1
        while j >= 0 and len(prev) < 90:
            if ev[j]['q'] is not None:
                prev.append(ev[j]['q'])
            j -= 1
        if len(prev) < 90:
            e['qRank'] = None; continue
        lt = sum(1 for v in prev if v < e['q']); eq = sum(1 for v in prev if v == e['q'])
        e['qRank'] = (lt + 0.5 * eq) / 90
    win = [e for e in ev if WIN_START <= e['T'] <= WIN_END]
    trades = [e for e in win if e['rank'] is not None and e['fprev'] > 0.0001 and e['rank'] >= 0.9]
    net = lambda e: None if e['rPost'] is None else e['rPost'] - 2 * C_SIDE
    out = {'events_all': len(ev), 'events_in_window': len(win),
           'in_window_missing_hourly_price': sum(1 for e in win if e['rPost'] is None),
           'trades': len(trades), 'trades_missing_price': sum(1 for e in trades if e['rPost'] is None)}
    # point-in-time margin between the settlement whose final rate is used (prevT) and the decision (T)
    margins = [(e['T'] - e['prevT']) / H for e in win]
    out['decision_margin_hours'] = {'min_all_in_window': min(margins), 'min_trades': min((e['T'] - e['prevT']) / H for e in trades),
                                     'trades_under_3h': sum(1 for e in trades if e['T'] - e['prevT'] < 3 * H),
                                     'in_window_under_3h': sum(1 for x in margins if x < 3)}
    tg = [e['rPost'] for e in trades if e['rPost'] is not None]
    tn = [net(e) for e in trades if e['rPost'] is not None]
    out['first_trade'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(trades[0]['T']))
    out['last_trade'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(trades[-1]['T']))
    out['trade_months'] = len({mon(e['T']) for e in trades})
    out['trades_by_year'] = {}
    for e in trades:
        y = time.gmtime(e['T']).tm_year; out['trades_by_year'][y] = out['trades_by_year'].get(y, 0) + 1
    out['meanGross_bps'] = bps(mean(tg)); out['meanNet_bps'] = bps(mean(tn))
    c1 = mboot(trades, net); out['ci1_bps'] = [bps(c1['lo']), bps(c1['hi'])]
    clock = [e for e in win if e['rPost'] is not None]
    out['clockOnly'] = {'n': len(clock), 'meanGross_bps': bps(mean([e['rPost'] for e in clock]))}
    out['diffVsClock_bps'] = bps(mean(tn) - mean([net(e) for e in clock]))
    c2 = mboot_diff(trades, net, clock, net); out['ci2_bps'] = [bps(c2['lo']), bps(c2['hi'])]; out['ci2_draws'] = c2['draws']
    rrule = [e for e in win if e['qRank'] is not None and e['q'] > 0 and e['qRank'] >= 0.9 and e['rPost'] is not None]
    out['recentReturnRule'] = {'n': len(rrule), 'meanGross_bps': bps(mean([e['rPost'] for e in rrule]))}
    half = len(trades) // 2
    h1 = [net(e) for e in trades[:half]]; h2 = [net(e) for e in trades[half:]]
    out['halves_bps'] = [bps(mean(h1)), bps(mean(h2))]
    out['without5best_bps'] = bps(mean(sorted(tn)[:-5]))
    out['at15bps_bps'] = bps(mean([g - 2 * 0.0015 for g in tg]))
    mres = []
    for e in trades:
        a = m1.get((e['T'], 'entry')); b = m1.get((e['T'], 'exit'))
        if a and b and a[0] == e['T'] + 120 and b[0] == e['T'] + 3720:
            mres.append(b[1] / a[1] - 1 - 2 * C_SIDE)
    out['minuteCheck'] = {'withData': len(mres), 'missing': len(trades) - len(mres), 'meanNet_bps': bps(mean(mres))}
    passes = {
        'c1': mean(tn) > 0 and c1['lo'] > 0,
        'c2': (mean(tn) - mean([net(e) for e in clock])) > 0 and c2['lo'] > 0,
        'c3': mean(tg) > mean([e['rPost'] for e in rrule]),
        'c4': mean(h1) > 0 and mean(h2) > 0,
        'c5': mean(sorted(tn)[:-5]) > 0 and mean([g - 2 * 0.0015 for g in tg]) > 0,
        'c6': (len(trades) - len(mres)) <= 0.1 * len(trades) and mean(mres) > 0,
    }
    out['pass'] = passes; out['SUPPORTED'] = all(passes.values())
    # descriptive checks (not decision criteria)
    d = {}
    ps = mboot(trades, lambda e: None if e['rPre'] is None else -e['rPre'] - 2 * C_SIDE)
    d['preShort'] = {'n': sum(1 for e in trades if e['rPre'] is not None),
                     'meanNet_bps': bps(mean([-e['rPre'] - 2 * C_SIDE for e in trades if e['rPre'] is not None])),
                     'ci': [bps(ps['lo']), bps(ps['hi'])]}
    neg = [e for e in win if e['rank'] is not None and e['fprev'] < 0 and e['rank'] <= 0.1 and e['rPost'] is not None]
    nb = mboot(neg, lambda e: -e['rPost'] - 2 * C_SIDE)
    d['negBranchShort'] = {'rule': 'fprev < 0 and trailing rank <= 0.1, short T -> T+1h', 'n': len(neg),
                           'meanNet_bps': bps(mean([-e['rPost'] - 2 * C_SIDE for e in neg])), 'ci': [bps(nb['lo']), bps(nb['hi'])]}
    d['late1h'] = {'n': sum(1 for e in trades if e['rLate'] is not None),
                   'meanNet_bps': bps(mean([e['rLate'] - 2 * C_SIDE for e in trades if e['rLate'] is not None]))}
    dec = {}
    for e in win:
        if e['rank'] is None or e['rPost'] is None:
            continue
        k = min(9, math.floor(e['rank'] * 10)); dec.setdefault(k, []).append(e['rPost'])
    d['byTrailingRankDecile'] = [[k, len(v), bps(mean(v))] for k, v in sorted(dec.items())]
    ab = [e for e in win if e['fprev'] > 0.0001 and e['rPost'] is not None]
    d['allAboveBaselineFunding'] = {'n': len(ab), 'meanGross_bps': bps(mean([e['rPost'] for e in ab]))}
    span_years = (trades[-1]['T'] - trades[0]['T']) / (365.25 * 86400)
    tpy = len(trades) / span_years
    acct = {}
    for notional in (1000, 10000):
        pnl = [notional * x - 2 * FIXED for x in tn]
        cum = peak = dd = 0.0
        for x in pnl:
            cum += x; peak = max(peak, cum); dd = min(dd, cum - peak)
        per = notional * mean(tn) - 2 * FIXED
        acct[f'usd{notional}'] = {'perTrade': round(per, 2), 'tradesPerYear': round(tpy, 1), 'perYear': round(per * tpy),
                                  'perYearCI': [round((notional * c1['lo'] - 2 * FIXED) * tpy), round((notional * c1['hi'] - 2 * FIXED) * tpy)],
                                  'total': round(sum(pnl)), 'maxDD': round(dd), 'activeSpanYears': round(span_years, 2)}
    d['account'] = acct
    d['breakEvenCostPerSide_bps'] = round(mean(tg) * 1e4 / 2, 2)
    out['descriptive'] = d
    return out, trades

def compare(study, out):
    snaps = sorted(glob.glob(os.path.join(study, '..', '..', 'browser-state', 'browser-state-snapF-*.json.gz')))
    if not snaps:
        print('(no browser snapshot found; skipping comparison)'); return None
    S = json.load(gzip.open(snaps[-1]))['data']
    res, desc = S['res'], S['desc']
    rows = []
    def cmp(label, a, b):
        rows.append((label, a, b, a == b))
    cmp('trades', out['trades'], res['trades']); cmp('trade months', out['trade_months'], res['months'])
    for k in ('meanGross_bps', 'meanNet_bps', 'ci1_bps', 'diffVsClock_bps', 'ci2_bps', 'halves_bps', 'without5best_bps', 'at15bps_bps', 'pass', 'SUPPORTED'):
        cmp(k, out[k], res[k])
    cmp('clockOnly', out['clockOnly'], res['clockOnly']); cmp('recentReturnRule', out['recentReturnRule'], res['recentReturnRule'])
    cmp('minuteCheck', out['minuteCheck'], res['minuteCheck'])
    od = out['descriptive']
    cmp('preShort', od['preShort'], desc['preShort'])
    cmp('negBranchShort n/mean/ci', [od['negBranchShort'][k] for k in ('n', 'meanNet_bps', 'ci')], [desc['negBranchShort'][k] for k in ('n', 'meanNet_bps', 'ci')])
    cmp('late1h', od['late1h'], desc['late1h']); cmp('byTrailingRankDecile', od['byTrailingRankDecile'], desc['byTrailingRankDecile'])
    cmp('allAboveBaselineFunding', od['allAboveBaselineFunding'], desc['allAboveBaselineFunding'])
    cmp('account $1k', od['account']['usd1000'], desc['account']['usd1000']); cmp('account $10k', od['account']['usd10000'], desc['account']['usd10000'])
    cmp('breakEvenCostPerSide_bps', od['breakEvenCostPerSide_bps'], desc['breakEvenCostPerSide_bps'])
    cmp('trade list (T values)', [e['T'] for e in REPLAY_TRADES], [e['T'] for e in S['trades']])
    for label, a, b, ok in rows:
        print(f"{'OK ' if ok else 'DIFF'} {label}: replay={json.dumps(a)} browser={json.dumps(b)}")
    return sum(1 for r in rows if not r[3])

if __name__ == '__main__':
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    study = args[0] if args else os.path.dirname(os.path.abspath(__file__))
    out, REPLAY_TRADES = replay(study)
    print(json.dumps({k: v for k, v in out.items()}, indent=1, default=str))
    ndiff = compare(study, out)
    if '--json' in sys.argv:
        p = sys.argv[sys.argv.index('--json') + 1]
        out['comparison_mismatches'] = ndiff
        json.dump(out, open(p, 'w'), indent=1, default=str)

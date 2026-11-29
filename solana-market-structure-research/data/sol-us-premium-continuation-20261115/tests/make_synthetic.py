#!/usr/bin/env python3
"""Synthetic inputs for protocol-006 offline tests (no network). Writes an aligned hourly CSV, Binance-style monthly
zips (microsecond open_time, deflate) and Coinbase-style JSON windows, matching p006.js manifest ids."""
import calendar, io, json, math, os, random, sys, zipfile

T0, N, HOUR = 1748736000, 12432, 3600
GRID0, STEP = 1706745600, 300 * HOUR


def build(out, seed, effect_bps, drop_frac=0.002, u_bad=0, big_p=0):
    rnd = random.Random(seed)
    os.makedirs(out, exist_ok=True)
    n_ext = N + 400   # a little room on both sides of the grid (Coinbase windows extend beyond it)
    off = 300
    true = [math.log(150.0)]; btc = [math.log(100000.0)]
    for _ in range(n_ext): true.append(true[-1] + rnd.gauss(0, 0.009)); btc.append(btc[-1] + rnd.gauss(0, 0.005))
    prem = [0.0] * (n_ext + 1); struct = 0.0; pending = [0.0] * (n_ext + 30)
    for j in range(n_ext + 1):
        struct += rnd.gauss(0, 0.00002)
        spike = 0.0012 * rnd.random() if rnd.random() < 0.04 else 0.0
        prem[j] = struct + rnd.gauss(0, 0.00025) + spike
        if spike > 0 and effect_bps:
            for k in range(2, 26): pending[j + k] += effect_bps / 1e4 / 24.0
    drift = 0.0
    C, B, U, X = {}, {}, {}, {}
    for j in range(n_ext + 1):
        drift += pending[j]
        t = T0 + (j - off) * HOUR
        lt = true[j] + drift
        u = 1.0 + rnd.gauss(0, 0.0002)
        b = math.exp(lt - prem[j] / 2) / u
        c = math.exp(lt + prem[j] / 2)
        C[t], B[t], U[t], X[t] = round(c, 2), round(b, 2), round(u, 5), round(math.exp(btc[j]) / u, 2)
    grid = [T0 + i * HOUR for i in range(N)]
    for series in (C, B, U, X):
        for t in rnd.sample(grid, int(drop_frac * N)): series.pop(t, None)
    for t in rnd.sample(grid, u_bad): U[t] = 1.05
    for t in rnd.sample(grid, big_p):
        if t in C: C[t] = round(C[t] * 1.05, 2)
    with open(os.path.join(out, 'hourly.csv'), 'w') as f:
        f.write('i,C,B,U,X\n')
        for i, t in enumerate(grid):
            f.write('%d,%s,%s,%s,%s\n' % (i, *(repr(s[t]) if t in s else '' for s in (C, B, U, X))))
    bodies = os.path.join(out, 'bodies'); os.makedirs(bodies, exist_ok=True)
    months = []
    y, m = 2025, 6
    while (y, m) <= (2026, 10):
        months.append((y, m)); m += 1
        if m > 12: m, y = 1, y + 1
    for sym, series in (('SOLUSDT', B), ('BTCUSDT', X)):
        for (y, m) in months:
            s0 = calendar.timegm((y, m, 1, 0, 0, 0)); s1 = calendar.timegm((y + (m == 12), m % 12 + 1, 1, 0, 0, 0))
            lines = []
            for t in range(s0, s1, HOUR):
                if t in series:
                    v = '%.8f' % series[t]
                    lines.append('%d,%s,%s,%s,%s,1.0,%d,1.0,10,0.5,0.5,0' % (t * 10**6, v, v, v, v, t * 10**6 + 3599999999))
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z: z.writestr('%s-1h-%d-%02d.csv' % (sym, y, m), '\n'.join(lines) + '\n')
            open(os.path.join(bodies, 'bn-%s-%d-%02d.zip' % (sym, y, m)), 'wb').write(buf.getvalue())

    def cb_window(series, s, e):
        rows = [[t, series[t] * 0.99, series[t] * 1.01, series[t], series[t], 12.5] for t in range(e, s - 1, -HOUR) if t in series]
        return json.dumps(rows, separators=(',', ':'))
    for k in range(38, 81):
        s = GRID0 + k * STEP; e = s + 299 * HOUR
        open(os.path.join(bodies, 'cb-SOL-USD-k%d.json' % k), 'w').write(cb_window(C, s, e))
    last = T0 + (N - 1) * HOUR; s = T0
    import datetime as dt
    while s <= last:
        e = min(s + 299 * HOUR, last)
        name = dt.datetime.fromtimestamp(s, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
        open(os.path.join(bodies, 'cb-USDT-USD-%s.json' % name), 'w').write(cb_window(U, s, e))
        s += STEP


if __name__ == '__main__':
    out, seed, eff = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
    extra = dict(a.split('=') for a in sys.argv[4:])
    build(out, seed, eff, drop_frac=float(extra.get('drop', 0.002)), u_bad=int(extra.get('u_bad', 0)), big_p=int(extra.get('big_p', 0)))

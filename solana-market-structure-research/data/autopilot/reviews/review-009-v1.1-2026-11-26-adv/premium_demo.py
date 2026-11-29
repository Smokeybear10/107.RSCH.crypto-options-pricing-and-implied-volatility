"""Adversarial tests of p009.premium_checks (the US funding sign/unit check), on synthetic series only.
usage: python3 -B -I premium_demo.py PDIR OUT.json"""
import importlib.util, json, math, sys

pdir, out = sys.argv[1], sys.argv[2]
spec = importlib.util.spec_from_file_location('p009_demo', pdir + '/p009.py')
pm = importlib.util.module_from_spec(spec); spec.loader.exec_module(pm)

def mul32(seed):
    s = [seed & 0xFFFFFFFF]
    def r():
        s[0] = (s[0] + 0x6D2B79F5) & 0xFFFFFFFF
        t = s[0]
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return r

def gauss(rnd):
    u1, u2 = max(rnd(), 1e-12), rnd()
    return math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2)

T0 = pm.k_of(2025, 9, 1)
N = 10000

def series(rho, sd_p_bps, k_smooth, noise_bps, mean_annual, seed=7, tick=None, spot=200.0):
    """True premium p_t: AR(1) per hour around a mean that gives mean_annual funding; the venue rate is the trailing
    k_smooth-hour average of p / 24 (a smoothed TWAP); the captured marks are a snapshot at the event with noise_bps of
    mark noise, optionally rounded to a price tick."""
    rnd = mul32(seed)
    mu = mean_annual / 8760.0 * 24.0
    sd = sd_p_bps * 1e-4
    x, hist, ev, mk = mu, [], {}, {}
    for i in range(N + k_smooth):
        x = mu + rho * (x - mu) + sd * math.sqrt(1 - rho * rho) * gauss(rnd)
        hist.append(x)
        if i >= k_smooth:
            t = T0 + (i - k_smooth) * 3600
            r = sum(hist[-k_smooth:]) / k_smooth / 24.0
            snap = x + noise_bps * 1e-4 * gauss(rnd)
            fm = spot * (1 + snap)
            if tick:
                fm = round(fm / tick) * tick
            ev[t] = float('%.12f' % r)
            mk[t] = (fm, spot)
    return ev, mk

def run(ev, mk):
    o, pr = pm.premium_checks(ev, mk)
    return {'slope': o.get('slope'), 'annual': o['mean_rate_annualized'], 'pass': not pr, 'problems': pr}

res = {'scenarios': []}
# 1. Grid: correct series vs the same series in wrong units (x8 per 8 h, x12 per 12 h, x24 per day = the premium itself)
for (rho, k, noise, label) in [(0.99, 1, 0.0, 'ideal: 1-h TWAP, no mark noise'),
                               (0.95, 8, 0.0, '8-h smoothing, persistent premium'),
                               (0.90, 24, 0.0, '24-h smoothing'),
                               (0.95, 1, 4.0, '1-h TWAP, 4 bps snapshot noise'),
                               (0.90, 8, 3.0, '8-h smoothing, 3 bps noise'),
                               (0.80, 24, 2.0, '24-h smoothing, 2 bps noise')]:
    ev, mk = series(rho, 3.0, k, noise, 0.04)
    row = {'model': label, 'rho': rho, 'smooth_h': k, 'noise_bps': noise}
    for mult in (1, 8, 12, 24):
        r = run({t: v * mult for t, v in ev.items()}, mk)
        row['x%d' % mult] = {'slope': round(r['slope'], 3) if r['slope'] is not None else None, 'pass': r['pass'],
                             'annualized': round(r['annual'], 3)}
    res['scenarios'].append(row)

# 2. Tie-breaking by the rate: marks rounded to a $0.01 tick at $200 (0.5 bps), rate unrelated to or opposite to the premium
for (label, rel) in [('rate unrelated to the premium', 0.0), ('rate OPPOSITE in sign to the premium (flipped)', -0.3)]:
    rnd = mul32(99)
    ev, mk = {}, {}
    for i in range(N):
        t = T0 + i * 3600
        p = 0.5e-4 * round(gauss(rnd) * 0.6)           # premium in whole ticks: mostly 0, some +-1 tick
        r = 0.5e-5 + rel * p / 24.0 + 1.2e-5 * gauss(rnd)
        ev[t] = float('%.12f' % r)
        mk[t] = (200.0 * (1 + p), 200.0)
    rr = run(ev, mk)
    # the same data binned without using the rate to break ties (sorted by premium, then by time)
    pts = sorted((((fm - sm) / sm / 24.0), t, ev[t]) for t, (fm, sm) in mk.items())
    n = len(pts); bins = [pts[i * n // 5:(i + 1) * n // 5] for i in range(5)]
    xs = [sum(a for a, _, _ in b) / len(b) for b in bins]; ys = [sum(c for _, _, c in b) / len(b) for b in bins]
    mx, my = sum(xs) / 5, sum(ys) / 5
    s2 = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    res['scenarios'].append({'model': 'tick-rounded marks; ' + label, 'frozen_check': {'slope': rr['slope'], 'pass': rr['pass']},
                             'same_data_ties_by_time_slope': s2, 'distinct_premium_values': len(set(round(a * 24 / 0.5e-4) for a, _, _ in pts))})
json.dump(res, open(out, 'x'), indent=1)
for s in res['scenarios']:
    print(json.dumps(s))

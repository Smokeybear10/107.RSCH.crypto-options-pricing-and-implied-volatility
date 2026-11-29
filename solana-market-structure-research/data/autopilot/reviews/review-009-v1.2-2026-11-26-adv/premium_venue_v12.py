"""The frozen v1.2 US sign/unit check (p009.premium_checks) on series built with the venue's published mechanism (CFTC filing,
Coinbase Derivatives submission 2026-44): Premium_h = TWAP over the hour of 20 three-minute samples of (F - S)/S/24;
FundingRate_h = 0.75 * Premium_h + 0.25 * FundingRate_{h-1}. The captured marks are one snapshot per event (the last sample),
optionally tick-rounded, with outliers, a bias at the event instant, or closed hours. The reported rate is mult x the true
rate (mult 1 is correct; -1 is a sign flip). 425 days (2025-09 .. 2026-10). Synthetic only.
Part 1 re-runs the v1.1 reviewer's grid (premium_venue_formula.py, rho 0.9/h, mean about 4%/yr) against v1.2.
Part 2 adds realistic variants. usage: python3 -B -I premium_venue_v12.py OUT.json"""
import importlib.util, json, math, sys
spec = importlib.util.spec_from_file_location('p009_v12', '/home/claude/work/review009v12/copy/p009.py')
pm = importlib.util.module_from_spec(spec); spec.loader.exec_module(pm)


def mul32(seed):
    s = [seed & 0xFFFFFFFF]
    def r():
        s[0] = (s[0] + 0x6D2B79F5) & 0xFFFFFFFF
        t = s[0]; t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return r


def g(rnd):
    u1, u2 = max(rnd(), 1e-12), rnd()
    return math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2)


T0, DAYS = pm.k_of(2025, 9, 1), 425
MULTS = (1, -1, 2, 0.5, 8, 12, 24, 100)


def build(seed, mean_fn, sd_m, rho, sd_e, tick=None, price=200.0, outlier=(0.0, 0.0), bias=0.0, closed=None):
    """mean_fn(h) -> mean premium (fraction) at hour h; sd_m: stationary hour-to-hour sd of the premium (bps);
    sd_e: 3-minute mark noise (bps); tick: price tick for both marks; outlier: (prob per event, size in bps);
    bias: snapshot bias at the event instant (bps); closed(h) -> True when no rate is published."""
    rnd = mul32(seed)
    m, prev, ev, mk = mean_fn(0), mean_fn(0) / 24, {}, {}
    for h in range(DAYS * 24):
        mu = mean_fn(h)
        m = mu + rho * (m - mu) + sd_m * 1e-4 * math.sqrt(1 - rho * rho) * g(rnd)
        samples = [m + sd_e * 1e-4 * g(rnd) for _ in range(20)]
        prem = sum(samples) / 20 / 24
        rate = 0.75 * prem + 0.25 * prev
        prev = rate
        if closed and closed(h):
            continue
        snap = samples[-1] + bias * 1e-4
        if outlier[0] and rnd() < outlier[0]:
            snap += outlier[1] * 1e-4 * (1 if rnd() < 0.5 else -1)
        S = price * (1 + 0.1 * math.sin(h / 2000.0))
        F = S * (1 + snap)
        if tick:
            S, F = round(S / tick) * tick, round(F / tick) * tick
        t = T0 + h * 3600
        ev[t] = float('%.12f' % rate)
        mk[t] = (F, S)
    return ev, mk


def verdict(ev, mk, mult):
    o, pr = pm.premium_checks({t: v * mult for t, v in ev.items()}, mk)
    v = 'PASS' if not pr else ('unverifiable' if any('unverifiable' in p for p in pr) else 'fail')
    return {'verdict': v, 'corr': None if o['corr'] is None else round(o['corr'], 3), 'beta': None if o['beta'] is None else round(o['beta'], 3),
            'level_t': None if o['level_t'] is None else round(o['level_t'], 1), 'level_ratio': None if o['level_ratio'] is None else round(o['level_ratio'], 3),
            'ann': round(o['mean_rate_annualized'], 4)}


def run(tag, **kw):
    ev, mk = build(**kw)
    row = {'case': tag}
    for mlt in MULTS:
        row['x%s' % mlt] = verdict(ev, mk, mlt)
    print(json.dumps({'case': tag, **{k: v['verdict'] + (' b=%s r=%s' % (v['beta'], v['level_ratio'])) for k, v in row.items() if k != 'case'}}), flush=True)
    return row


rows = []
mu4 = 0.04 / 8760 * 24                              # a mean premium giving about 4 %/yr of funding
k = 0
for sd_m in (1.0, 2.0, 4.0):
    for sd_e in (0.0, 1.0, 2.0, 4.0, 8.0):
        k += 1
        rows.append(run('v1.1 grid rho 0.9 sd_m %g sd_e %g' % (sd_m, sd_e), seed=k, mean_fn=lambda h: mu4, sd_m=sd_m, rho=0.9, sd_e=sd_e))
wave = lambda amp_bp, mean_bp, days: (lambda h: (mean_bp + amp_bp * math.sin(2 * math.pi * h / (24.0 * days))) * 1e-4)
rows.append(run('slow premium, negative stretches (1 bp mean, 3 bp 60-day wave), tick 0.01', seed=101, mean_fn=wave(3.0, 1.0, 60), sd_m=1.0,
                rho=0.995, sd_e=4.0, tick=0.01))
rows.append(run('zero mean, 2 bp 30-day wave, one closed hour a day, tick 0.01', seed=102, mean_fn=wave(2.0, 0.0, 30), sd_m=2.0, rho=0.97,
                sd_e=4.0, tick=0.01, closed=lambda h: h % 24 == 22))
rows.append(run('tiny premium 0.3 bp, $150, tick 0.01 (0.67 bp)', seed=103, mean_fn=lambda h: 0.3e-4, sd_m=0.5, rho=0.97, sd_e=2.0, tick=0.01,
                price=150.0))
rows.append(run('outliers: 0.2% of snapshots off by 50 bp', seed=104, mean_fn=lambda h: mu4, sd_m=1.0, rho=0.97, sd_e=2.0, outlier=(0.002, 50.0)))
rows.append(run('outliers: 1% of snapshots off by 100 bp, near-zero mean', seed=105, mean_fn=wave(1.0, 0.2, 45), sd_m=1.0, rho=0.97, sd_e=2.0,
                outlier=(0.01, 100.0)))
rows.append(run('funding-instant dip: snapshot 0.5 bp below the TWAP, 1 bp mean', seed=106, mean_fn=lambda h: 1.0e-4, sd_m=0.5, rho=0.97, sd_e=2.0,
                bias=-0.5))
rows.append(run('funding-instant dip: snapshot 0.7 bp below, 1 bp mean', seed=107, mean_fn=lambda h: 1.0e-4, sd_m=0.5, rho=0.97, sd_e=2.0,
                bias=-0.7))
summ = {'cases': len(rows)}
for mlt in MULTS:
    vs = [r['x%s' % mlt]['verdict'] for r in rows]
    summ['x%s' % mlt] = {v: vs.count(v) for v in ('PASS', 'fail', 'unverifiable')}
print(json.dumps(summ))
json.dump({'summary': summ, 'rows': rows}, open(sys.argv[1], 'x'), indent=1)

"""The frozen US sign/unit check (p009.premium_checks) on series built with the venue's published mechanism (CFTC filing,
Coinbase Derivatives submission 2026-44, perp-style futures): Premium_h = TWAP over the hour of 20 three-minute samples of
(F - S)/S/24; FundingRate_h = 0.75 * Premium_h + 0.25 * FundingRate_{h-1}. The captured marks are taken as the 3-minute
marks at the event (the last sample). m = the slow hour-to-hour premium (AR(1), rho 0.9/h); e = 3-minute mark noise
(thin nano book). Synthetic only. usage: python3 -B -I premium_venue_formula.py PDIR OUT.json"""
import importlib.util, json, math, sys
spec = importlib.util.spec_from_file_location('p009_v', sys.argv[1] + '/p009.py')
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
    u1, u2 = max(rnd(), 1e-12), rnd(); return math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2)

T0, N = pm.k_of(2025, 9, 1), 10000
rows = []
for sd_m in (1.0, 2.0, 4.0):           # bps, hour-to-hour premium variation
    for sd_e in (0.0, 1.0, 2.0, 4.0, 8.0):   # bps, 3-minute mark noise
        rnd = mul32(int(sd_m * 100 + sd_e * 7))
        mu = 0.04 / 8760 * 24              # mean premium giving about 4 %/yr funding
        m, prev, ev, mk = mu, mu / 24, {}, {}
        for h in range(N):
            m = mu + 0.9 * (m - mu) + sd_m * 1e-4 * math.sqrt(1 - 0.81) * g(rnd)
            samples = [m + sd_e * 1e-4 * g(rnd) for _ in range(20)]
            prem = sum(samples) / 20 / 24
            rate = 0.75 * prem + 0.25 * prev
            prev = rate
            t = T0 + h * 3600
            ev[t] = float('%.12f' % rate)
            mk[t] = (200.0 * (1 + samples[-1]), 200.0)
        row = {'hourly_premium_sd_bps': sd_m, 'three_min_noise_bps': sd_e}
        for mult in (1, 8, 12, 24):
            o, pr = pm.premium_checks({t: v * mult for t, v in ev.items()}, mk)
            row['x%d' % mult] = '%s slope %.2f ann %.2f' % ('PASS' if not pr else 'fail', o.get('slope') or float('nan'), o['mean_rate_annualized'])
        rows.append(row)
        print(json.dumps(row))
json.dump(rows, open(sys.argv[2], 'x'), indent=1)

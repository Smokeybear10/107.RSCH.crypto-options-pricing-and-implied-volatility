"""Tie-breaking by the rate in p009.premium_checks: marks rounded to a $0.01 tick at $200 (premium mostly 0 or +-1 tick),
rate = 0.5e-5 + rel * premium/24 + noise. rel = -1 is an exactly sign-flipped rate. Synthetic only.
usage: python3 -B -I tie_explore.py PDIR OUT.json"""
import importlib.util, json, math, sys
spec = importlib.util.spec_from_file_location('p', sys.argv[1] + '/p009.py'); pm = importlib.util.module_from_spec(spec); spec.loader.exec_module(pm)
def mul32(seed):
    s = [seed & 0xFFFFFFFF]
    def r():
        s[0] = (s[0] + 0x6D2B79F5) & 0xFFFFFFFF
        t = s[0]; t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return r
def gauss(rnd):
    u1, u2 = max(rnd(), 1e-12), rnd(); return math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2)
T0 = pm.k_of(2025, 9, 1)
rows = []
for rel in (0.0, -1.0):
    for rs in (0.8e-5, 1.2e-5, 2e-5):
        for psd in (0.45, 0.5, 0.55):
            rnd = mul32(99); ev, mk = {}, {}
            for i in range(10000):
                t = T0 + i * 3600; p = 0.5e-4 * round(gauss(rnd) * psd); r = 0.5e-5 + rel * p / 24.0 + rs * gauss(rnd)
                ev[t] = float('%.12f' % r); mk[t] = (200.0 * (1 + p), 200.0)
            o, pr = pm.premium_checks(ev, mk)
            row = {'rate_vs_premium': 'unrelated' if rel == 0 else 'sign-flipped (-p/24)', 'rate_noise': rs, 'premium_sd_ticks': psd,
                   'slope': round(o.get('slope') or 0, 3), 'pass': not pr, 'annualized': round(o['mean_rate_annualized'], 3)}
            rows.append(row); print(json.dumps(row))
json.dump(rows, open(sys.argv[2], 'x'), indent=1)

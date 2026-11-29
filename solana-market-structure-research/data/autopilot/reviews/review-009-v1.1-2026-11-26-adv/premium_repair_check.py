"""Candidate repair for the US unit check, on the venue-mechanism series of premium_venue_formula.py: average the rate and the
snapshot premium/24 per UTC day; OLS slope of daily mean rate on daily mean premium/24 (no binning, no tie-break on the rate);
corrected unit slope beta = slope / corr^2 (the noise is in the snapshot marks, not in the smoothed rate); pass iff
corr >= 0.5 and beta in [0.5, 2]; |corr| < 0.5 is 'unverifiable'; anything else fails.
The same rule is applied to the 8x, 12x and 24x series. Synthetic only. usage: python3 -B -I premium_repair_check.py OUT.json"""
import json, math, sys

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

def rule(xd, yd):
    n = len(xd); mx, my = sum(xd) / n, sum(yd) / n
    sxy = sum((a - mx) * (b - my) for a, b in zip(xd, yd)); sxx = sum((a - mx) ** 2 for a in xd); syy = sum((b - my) ** 2 for b in yd)
    slope, corr = sxy / sxx, sxy / math.sqrt(sxx * syy)
    beta = slope / corr ** 2 if corr > 0 else float('nan')     # errors-in-variables correction: the noise is in the snapshot marks
    verdict = 'unverifiable' if abs(corr) < 0.5 else ('PASS' if corr > 0 and 0.5 <= beta <= 2.0 else 'fail')
    return beta, corr, verdict

rows, wrong_passes, correct_passes, correct_fails = [], 0, 0, 0
for rho in (0.9, 0.97):
    for sd_m in (1.0, 2.0, 4.0):
        for sd_e in (0.0, 2.0, 4.0, 8.0):
            rnd = mul32(int(sd_m * 100 + sd_e * 7 + rho * 1000))
            mu = 0.04 / 8760 * 24
            m, prev, r_h, x_h = mu, mu / 24, [], []
            for h in range(10224):
                m = mu + rho * (m - mu) + sd_m * 1e-4 * math.sqrt(1 - rho * rho) * g(rnd)
                samples = [m + sd_e * 1e-4 * g(rnd) for _ in range(20)]
                rate = 0.75 * sum(samples) / 20 / 24 + 0.25 * prev
                prev = rate
                r_h.append(rate); x_h.append(samples[-1] / 24)
            xd = [sum(x_h[i:i + 24]) / 24 for i in range(0, len(x_h) - 23, 24)]
            yd = [sum(r_h[i:i + 24]) / 24 for i in range(0, len(r_h) - 23, 24)]
            row = {'rho_per_h': rho, 'hourly_premium_sd_bps': sd_m, 'three_min_noise_bps': sd_e}
            for mult in (1, 8, 12, 24):
                s, c, v = rule(xd, [y * mult for y in yd])
                row['x%d' % mult] = '%s beta %.2f corr %.2f' % (v, s, c)
                if mult == 1:
                    correct_passes += v == 'PASS'; correct_fails += v == 'fail'
                else:
                    wrong_passes += v == 'PASS'
            rows.append(row); print(json.dumps(row))
summary = {'cases': len(rows), 'correct_unit_passes': correct_passes, 'correct_unit_fails': correct_fails,
           'correct_unit_unverifiable': len(rows) - correct_passes - correct_fails, 'wrong_unit_passes': wrong_passes}
print(json.dumps(summary))
json.dump({'summary': summary, 'rows': rows}, open(sys.argv[1], 'x'), indent=1)

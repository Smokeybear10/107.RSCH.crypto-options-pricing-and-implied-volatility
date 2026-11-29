"""Coverage rules of the frozen v1.6 US gate under an undocumented page cap on the funding-rate answer (the reference documents
no pagination). For each cap N, every trading date's answer keeps only N of its events (the first N or the last N in time), on
the fixture's documented cleared-date model (America/Chicago, Friday 5 PM to Monday, holidays to the next trading day, the weekly
closure). The gate's coverage, monthly and per-day rules are applied exactly as p009.analyze does (u0 = 2025-09-01, T1 =
2026-11-01). Pure computation on hour stamps (no rates, no network).  usage: python3 -B -I pagination_sweep.py OUT.json"""
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location('t16', '/home/claude/work/review009v16/copy/test_p009.py')
T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
HOUR, DAY = T.HOUR, T.DAY
u0, T1 = T.kt(2025, 9, 1), T.kt(2026, 11, 1)
dates = []
d = T.kt(2025, 8, 18)
while d <= T.kt(2026, 11, 4):
    dates.append(T.iday(d)); d += DAY
hours = list(range(u0 + HOUR, T1, HOUR))


def gate(have):
    cov = sum(1 for t in hours if t in have) / len(hours)
    dc = {}
    for t in hours:
        dc.setdefault(t // DAY * DAY, 0)
        dc[t // DAY * DAY] += t in have
    thin = [T.iday(k) for k in sorted(dc) if dc[k] < 12]
    mon = {}
    for t in hours:
        m = T.iday(t)[:7]
        mon.setdefault(m, [0, 0]); mon[m][0] += t in have; mon[m][1] += 1
    mthin = [m for m, (a, b) in mon.items() if a / b < 0.8]
    return cov, thin, mthin


out = {}
base = set()
for dt in dates:
    base |= set(t for t in T.CLEARED.get(dt, []) if not T.closed(t))
cov0 = gate(base)[0]
for keep in ('first', 'last'):
    for N in list(range(20, 101, 4)) + [23, 47, 48, 49, 71, 72, 95, 96]:
        have = set()
        for dt in dates:
            ev = sorted(t for t in T.CLEARED.get(dt, []) if not T.closed(t))
            have |= set(ev[:N] if keep == 'first' else ev[-N:])
        cov, thin, mthin = gate(have)
        lost = len([t for t in hours if t in base and t not in have])
        ok = cov >= 0.90 and not thin and not mthin
        out['%s_%03d' % (keep, N)] = {'cap': N, 'keep': keep, 'coverage': round(cov, 4), 'hours_lost_vs_no_cap': lost,
                                      'thin_days': len(thin), 'first_thin': thin[:3], 'thin_months': mthin, 'coverage_rules_pass': ok}
rows = sorted(out.values(), key=lambda r: (r['keep'], r['cap']))
print('no-cap coverage %.4f' % cov0)
for r in rows:
    print('%-5s N=%3d cov=%.4f lost=%4d thin_days=%3d months=%s pass=%s %s' % (r['keep'], r['cap'], r['coverage'], r['hours_lost_vs_no_cap'],
          r['thin_days'], r['thin_months'], r['coverage_rules_pass'], r['first_thin'][:1]))
json.dump({'no_cap_coverage': cov0, 'rows': rows}, open(sys.argv[1], 'x'), indent=1)

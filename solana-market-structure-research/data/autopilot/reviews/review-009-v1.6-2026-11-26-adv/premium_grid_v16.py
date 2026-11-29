"""The frozen v1.6 sign/unit check (p009.premium_checks; verdict verified / failed / unverifiable) on series built with the venue's
published mechanism (hourly TWAP of 20 three-minute samples of (F - S)/S/24, EMA 0.75/0.25, one snapshot per event), using the
v1.2 reviewer's generator verbatim, rates published with 6 decimals as in the API example ('0.000100'), marks tick-rounded.
Part 1 re-runs the v1.4 reviewer's grid (mean 0-3 bp, hourly sd 0.2-1 bp, snapshot noise 8-16 bp, one closed hour a week).
Part 2 re-runs the v1.2 reviewer's realistic variants (waves, negative stretches, outliers, funding-instant dips).
Part 3 (new): a small snapshot bias (the snapshot premium a fraction of a bp off the hourly TWAP) at small mean premia, where
C8 is false under every reading: the verdict becomes 'failed' (a gate problem), not 'unverifiable'.
For each case and each multiplier of the published rate (1 correct, -1 sign flip, 2, 0.5, 3, 8, 12, 24, 100) the verdict is
reported. Synthetic only.  usage: python3 -B -I premium_grid_v15.py OUT.json"""
import json, math, sys, importlib.util
spec = importlib.util.spec_from_file_location('p009_v16', '/home/claude/work/review009v16/copy/p009.py')
pm = importlib.util.module_from_spec(spec); spec.loader.exec_module(pm)
src = open('/home/claude/work/review009v12/demos/premium_venue_v12.py').read()
ns = {'pm': pm, 'math': math, 'json': json}
exec(src[src.index('def mul32'):src.index('def verdict(')], ns)
build = ns['build']
MULTS = (1, -1, 2, 0.5, 3, 8, 12, 24, 100)


def verdict(ev, mk, mult):
    o, pr = pm.premium_checks({t: v * mult for t, v in ev.items()}, mk)
    gate_problem = bool(pr)
    return {'verdict': o['verdict'], 'gate_problem': gate_problem,
            'corr': None if o['corr'] is None else round(o['corr'], 3), 'beta': None if o['beta'] is None else round(o['beta'], 3),
            'level_t': None if o['level_t'] is None else round(o['level_t'], 1),
            'level_ratio': None if o['level_ratio'] is None else round(o['level_ratio'], 3)}


def run(tag, **kw):
    ev, mk = build(**kw)
    ev = {t: math.floor(v * 1e6 + 0.5) / 1e6 for t, v in ev.items()}          # 6 decimals, as the API example
    row = {'case': tag}
    for mlt in MULTS:
        row['x%s' % mlt] = verdict(ev, mk, mlt)
    ann = pm.mean(list(ev.values())) * 8760.0
    row['funding_on_notional_per_year_x1'] = round(ann, 5)
    row['funding_on_capital_per_year_x1'] = round(0.625 * ann, 5)
    print(json.dumps({'case': tag, 'ann_capital': row['funding_on_capital_per_year_x1'],
                      **{k: v['verdict'] + (' c=%s b=%s t=%s r=%s' % (v['corr'], v['beta'], v['level_t'], v['level_ratio']))
                         for k, v in row.items() if k in ('x1', 'x-1', 'x2', 'x0.5', 'x12', 'x100')}}), flush=True)
    return row


rows, k = {'part1': [], 'part2': [], 'part3': []}, 700
weekly_closed = lambda h: (h % 168) == 100
for mean_bp in (0.0, 0.1, 0.2, 0.3, 0.5, 1.0, 3.0):
    for sd_m, sd_e in ((0.2, 8.0), (0.3, 12.0), (0.5, 16.0), (1.0, 16.0)):
        k += 1
        rows['part1'].append(run('P1 mean %.1f bp, hourly sd %.1f bp, rho 0.99, snapshot noise %g bp' % (mean_bp, sd_m, sd_e), seed=k,
                                 mean_fn=(lambda m: (lambda h: m * 1e-4))(mean_bp), sd_m=sd_m, rho=0.99, sd_e=sd_e, tick=0.01,
                                 closed=weekly_closed))
mu4 = 0.04 / 8760 * 24
wave = lambda amp_bp, mean_bp, days: (lambda h: (mean_bp + amp_bp * math.sin(2 * math.pi * h / (24.0 * days))) * 1e-4)
rows['part2'].append(run('P2 slow premium, negative stretches (1 bp mean, 3 bp 60-day wave), tick 0.01', seed=101, mean_fn=wave(3.0, 1.0, 60),
                         sd_m=1.0, rho=0.995, sd_e=4.0, tick=0.01))
rows['part2'].append(run('P2 zero mean, 2 bp 30-day wave, one closed hour a day, tick 0.01', seed=102, mean_fn=wave(2.0, 0.0, 30), sd_m=2.0,
                         rho=0.97, sd_e=4.0, tick=0.01, closed=lambda h: h % 24 == 22))
rows['part2'].append(run('P2 tiny premium 0.3 bp, $150, tick 0.01', seed=103, mean_fn=lambda h: 0.3e-4, sd_m=0.5, rho=0.97, sd_e=2.0,
                         tick=0.01, price=150.0))
rows['part2'].append(run('P2 outliers: 0.2% of snapshots off by 50 bp', seed=104, mean_fn=lambda h: mu4, sd_m=1.0, rho=0.97, sd_e=2.0,
                         outlier=(0.002, 50.0)))
rows['part2'].append(run('P2 funding-instant dip 0.5 bp, 1 bp mean', seed=106, mean_fn=lambda h: 1.0e-4, sd_m=0.5, rho=0.97, sd_e=2.0, bias=-0.5))
rows['part2'].append(run('P2 funding-instant dip 0.7 bp, 1 bp mean', seed=107, mean_fn=lambda h: 1.0e-4, sd_m=0.5, rho=0.97, sd_e=2.0, bias=-0.7))
for mean_bp in (0.2, 0.3, 0.5, 0.8):
    for bias in (-0.3, -0.15, 0.15, 0.3, 0.6):
        for sd_e in (2.0, 8.0):
            k += 1
            rows['part3'].append(run('P3 mean %.1f bp, snapshot bias %+.2f bp, hourly sd 0.5 bp, snapshot noise %g bp, tick 0.01' % (mean_bp, bias, sd_e),
                                     seed=k, mean_fn=(lambda m: (lambda h: m * 1e-4))(mean_bp), sd_m=0.5, rho=0.97, sd_e=sd_e, tick=0.01,
                                     bias=bias, closed=weekly_closed))
summ = {}
for part, rs in rows.items():
    s = {'cases': len(rs)}
    for mlt in MULTS:
        vs = [r['x%s' % mlt]['verdict'] for r in rs]
        s['x%s' % mlt] = {v: vs.count(v) for v in ('verified', 'failed', 'unverifiable')}
    summ[part] = s
summ['part3_correct_unit_failed'] = [(r['case'], r['funding_on_capital_per_year_x1'], r['x1']['level_ratio'], r['x1']['level_t'])
                                     for r in rows['part3'] if r['x1']['verdict'] == 'failed']
print(json.dumps(summ, indent=1))
json.dump({'summary': summ, 'rows': rows}, open(sys.argv[1], 'x'), indent=1)

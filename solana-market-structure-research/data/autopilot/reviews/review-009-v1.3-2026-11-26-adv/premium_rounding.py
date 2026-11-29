"""The frozen v1.3 sign/unit check (p009.premium_checks; unchanged from v1.2) on venue-formula series whose funding_rate is
published with 6 decimals, as in the API reference example ('0.000100'), instead of the 12 decimals used by the v1.2
reviewer's grid. Generator: the v1.2 reviewer's build() (hourly TWAP of 20 three-minute samples of (F-S)/S/24, EMA 0.75/0.25,
one snapshot per event, marks tick-rounded to 0.01 at about $200), with the rate rounded to 1e-6. Units x1 (correct), -1, 2,
0.5, 8, 12, 24, 100. Synthetic only.  usage: python3 -B -I premium_rounding.py OUT.json"""
import importlib.util, json, math, sys
spec = importlib.util.spec_from_file_location('p009_v13', '/home/claude/work/review009v13/copy/p009.py')
pm = importlib.util.module_from_spec(spec); spec.loader.exec_module(pm)
spec2 = importlib.util.spec_from_file_location('pv12', '/home/claude/work/review009v12/demos/premium_venue_v12.py')
src = open('/home/claude/work/review009v12/demos/premium_venue_v12.py').read()
# reuse the v1.2 reviewer's generator verbatim (only its function definitions), against the v1.3 p009
ns = {'pm': pm, 'math': math, 'json': json}
start, end = src.index('def mul32'), src.index('def run(')
exec(src[start:end], ns)
build, verdict, MULTS = ns['build'], ns['verdict'], ns['MULTS']
T0, DAYS = ns['T0'], ns['DAYS']


def run(tag, decimals, **kw):
    ev, mk = build(**kw)
    q = 10.0 ** decimals
    ev = {t: math.floor(v * q + 0.5) / q for t, v in ev.items()}       # published rate rounded to `decimals`
    row = {'case': tag, 'decimals': decimals}
    for mlt in MULTS:
        row['x%s' % mlt] = verdict(ev, mk, mlt)
    print(json.dumps({'case': tag, 'dec': decimals, **{k: v['verdict'] + (' b=%s r=%s' % (v['beta'], v['level_ratio']))
                                                       for k, v in row.items() if k.startswith('x')}}), flush=True)
    return row


rows = []
k = 500
for mean_bp in (5.0, 3.0, 1.0, 0.5, 0.3):
    for sd_m in (0.5, 2.0):
        k += 1
        rows.append(run('mean %.1f bp, sd %.1f bp, rho 0.97, 3-min noise 2 bp, tick 0.01' % (mean_bp, sd_m), 6, seed=k,
                        mean_fn=(lambda m: (lambda h: m * 1e-4))(mean_bp), sd_m=sd_m, rho=0.97, sd_e=2.0, tick=0.01))
wave = lambda amp_bp, mean_bp, days: (lambda h: (mean_bp + amp_bp * math.sin(2 * math.pi * h / (24.0 * days))) * 1e-4)
rows.append(run('zero mean, 2 bp 30-day wave, tick 0.01', 6, seed=601, mean_fn=wave(2.0, 0.0, 30), sd_m=1.0, rho=0.97, sd_e=2.0, tick=0.01))
rows.append(run('1 bp mean, 3 bp 60-day wave (negative stretches), tick 0.01', 6, seed=602, mean_fn=wave(3.0, 1.0, 60), sd_m=1.0, rho=0.995,
                sd_e=4.0, tick=0.01))
summ = {'cases': len(rows)}
for mlt in MULTS:
    vs = [r['x%s' % mlt]['verdict'] for r in rows]
    summ['x%s' % mlt] = {v: vs.count(v) for v in ('PASS', 'fail', 'unverifiable')}
print(json.dumps(summ))
json.dump({'summary': summ, 'rows': rows}, open(sys.argv[1], 'x'), indent=1)
